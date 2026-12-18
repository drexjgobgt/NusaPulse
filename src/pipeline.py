"""NusaPulse daily pipeline: extract -> validate -> load -> model -> explain."""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import math

import pandas as pd

from config import settings
from src import db, seed
from src.ai_engine import gemini
from src.extractors import bapanas, bmkg, news_rss, openmeteo, pihps, nasa_power
from src.loaders import parquet_archiver
from src.transformers import quality_gate, stats_engine
from src.transformers.entity_resolver import EntityResolver, normalize
from src.utils import notifier

log = logging.getLogger("nusapulse")

MART_COLUMNS = [
    "observation_date",
    "regency_bps_code",
    "commodity_id",
    "price_idr",
    "dod_pct",
    "wow_pct",
    "rainfall_mm",
    "rainfall_7d",
    "rainfall_14d",
    "z_score",
    "is_anomaly",
    "anomaly_direction",
]


def _prefer_live(base: pd.DataFrame, live: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    if live.empty:
        return base
    combined = pd.concat([base, live], ignore_index=True)
    combined["observation_date"] = pd.to_datetime(combined["observation_date"]).dt.date
    combined["_live"] = combined["source_system"].ne("SEED")
    return (
        combined.sort_values("_live", kind="stable")
        .drop_duplicates(keys, keep="last")
        .drop(columns="_live")
        .reset_index(drop=True)
    )


def read_reference_data() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Read the CSV reference files without opening the warehouse."""
    regions = pd.read_csv(
        settings.ROOT / "config" / "regions_seed.csv",
        dtype={"province_bps_code": str, "regency_bps_code": str},
    ).rename(columns={"adm4": "bmkg_adm4_code"})
    commodities = pd.read_csv(settings.ROOT / "config" / "commodities_seed.csv")
    aliases = pd.read_csv(settings.ROOT / "config" / "region_mapping_seed.csv", dtype=str)
    return regions, commodities, aliases


def load_reference_data(con, regions: pd.DataFrame, commodities: pd.DataFrame, aliases: pd.DataFrame) -> None:
    provinces = regions[
        ["province_bps_code", "province_name", "iso_code"]
    ].drop_duplicates("province_bps_code")
    db.upsert(
        con, "silver.ref_provinces", provinces,
        ["province_bps_code", "province_name", "iso_code"], ["province_bps_code"],
    )
    db.upsert(
        con,
        "silver.ref_regencies",
        regions,
        [
            "regency_bps_code",
            "province_bps_code",
            "regency_name",
            "latitude",
            "longitude",
            "is_production_hub",
            "bmkg_adm4_code",
            "price_multiplier",
        ],
        ["regency_bps_code"],
    )
    db.upsert(
        con, "silver.ref_commodities", commodities,
        ["commodity_id", "commodity_name", "category", "standard_unit", "base_price"],
        ["commodity_id"],
    )
    db.upsert(
        con,
        "silver.entity_mapping_aliases",
        aliases.rename(columns={"regency_bps_code": "mapped_regency_bps_code"}),
        ["source_system", "raw_location_string", "mapped_regency_bps_code"],
        ["source_system", "raw_location_string"],
    )


def _load_silver(con, food, weather, rejected) -> None:
    db.upsert(
        con, "silver.silver_food_prices", food,
        ["regency_bps_code", "commodity_id", "observation_date", "price_idr",
         "is_interpolated", "source_system", "source_unit"],
        ["regency_bps_code", "commodity_id", "observation_date"],
    )
    db.upsert(
        con, "silver.silver_weather_daily", weather,
        ["regency_bps_code", "observation_date", "rainfall_mm", "temp_avg_c",
         "humidity_pct", "weather_condition_code", "source_system"],
        ["regency_bps_code", "observation_date"],
    )
    quarantined = quality_gate.insert_quarantine(con, rejected)
    if quarantined:
        log.warning("quarantined %s invalid rows", quarantined)


def _pending_anomalies(con, use_ai: bool) -> pd.DataFrame:
    """Anomalies that need an explanation, including events whose numbers changed."""
    return con.execute(
        """
        SELECT m.observation_date, m.regency_bps_code, m.commodity_id, m.price_idr,
               m.wow_pct, m.z_score, m.rainfall_14d,
               r.regency_name, c.commodity_name
        FROM gold.fact_commodity_weather_mart m
        LEFT JOIN silver.ref_regencies r USING (regency_bps_code)
        LEFT JOIN silver.ref_commodities c USING (commodity_id)
        LEFT JOIN gold.fact_anomaly_events e
          ON e.regency_bps_code = m.regency_bps_code
         AND e.commodity_id = m.commodity_id
         AND e.observation_date = m.observation_date
        WHERE m.is_anomaly
          AND (
            e.event_id IS NULL
            OR (e.wow_pct IS NULL) <> (m.wow_pct IS NULL)
            OR abs(e.wow_pct - m.wow_pct) > 0.01
            OR (e.z_score IS NULL) <> (m.z_score IS NULL)
            OR abs(e.z_score - m.z_score) > 0.01
            OR (? AND e.ai_provider = 'rule-based-fallback')
          )
        ORDER BY m.observation_date DESC
        LIMIT ?
        """,
        [use_ai, settings.MAX_AI_CALLS],
    ).df()


def _explain_rows(pending: pd.DataFrame, use_ai: bool) -> list[dict]:
    """Network work: news and optional model explanation, away from the warehouse lock."""
    events = []
    for row in pending.itertuples():
        observation = pd.Timestamp(row.observation_date).date()
        news = (
            news_rss.fetch(row.commodity_name, row.regency_name, until=observation)
            if use_ai else []
        )
        rainfall = row.rainfall_14d
        rainfall = None if rainfall is None or pd.isna(rainfall) else float(rainfall)
        context = {
            "commodity": row.commodity_name,
            "region": row.regency_name,
            "observation_date": str(row.observation_date),
            "price_idr": float(row.price_idr),
            "wow_pct": float(row.wow_pct or 0),
            "z_score": None if row.z_score is None or pd.isna(row.z_score) else float(row.z_score),
            "rainfall_14d": rainfall,
        }
        explanation, provider = (
            gemini.explain(context, news) if use_ai else
            (gemini.fallback_explanation(context, news), "rule-based-fallback")
        )
        events.append({
            "event_id": hashlib.sha256(
                f"{row.regency_bps_code}|{row.commodity_id}|{row.observation_date}".encode()
            ).hexdigest()[:16],
            "observation_date": row.observation_date,
            "regency_bps_code": row.regency_bps_code,
            "commodity_id": int(row.commodity_id),
            "z_score": context["z_score"],
            "wow_pct": context["wow_pct"],
            "explanation": explanation,
            "news": news,
            "provider": provider,
        })
    return events


def _safe_confidence(value) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    return number if math.isfinite(number) else 0.0


def _store_events(con, events: list[dict]) -> int:
    for event in events:
        explanation = event.get("explanation") or {}
        news_links = [
            str(item["link"]) for item in (event.get("news") or [])
            if isinstance(item, dict) and item.get("link")
        ]
        con.execute(
            "INSERT INTO gold.fact_anomaly_events (event_id, observation_date, "
            "regency_bps_code, commodity_id, z_score, wow_pct, root_cause_category, "
            "confidence_score, summary_explanation_id, recommended_action, news_links, "
            "ai_provider) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CAST(? AS JSON), ?) "
            "ON CONFLICT (event_id) DO UPDATE SET "
            "z_score = EXCLUDED.z_score, wow_pct = EXCLUDED.wow_pct, "
            "root_cause_category = EXCLUDED.root_cause_category, "
            "confidence_score = EXCLUDED.confidence_score, "
            "summary_explanation_id = EXCLUDED.summary_explanation_id, "
            "recommended_action = EXCLUDED.recommended_action, "
            "news_links = EXCLUDED.news_links, ai_provider = EXCLUDED.ai_provider",
            [
                event["event_id"],
                event["observation_date"],
                event["regency_bps_code"],
                event["commodity_id"],
                event["z_score"],
                event["wow_pct"],
                str(explanation.get("root_cause_category") or "TIDAK_DIKETAHUI"),
                _safe_confidence(explanation.get("confidence_score", 0)),
                str(explanation.get("summary_explanation_id") or ""),
                str(explanation.get("recommended_action") or ""),
                json.dumps(news_links),
                event["provider"],
            ],
        )
    return len(events)


def _sources(frame: pd.DataFrame) -> set[str]:
    if frame is None or frame.empty or "source_system" not in frame:
        return set()
    return {source for source in frame["source_system"].dropna() if source != "SEED"}


def _rows_for(frame: pd.DataFrame, source: str) -> pd.DataFrame:
    if frame is None or frame.empty or "source_system" not in frame:
        return pd.DataFrame()
    return frame[frame["source_system"].eq(source)]


def _record_runs(
    con, domain: str, fetched: pd.DataFrame, valid: pd.DataFrame, attempted=()
) -> list[dict]:
    """Persist one attempt per source so an empty response is visible, not just an old date."""
    sources = _sources(fetched) | _sources(valid) | set(attempted)
    runs = []
    for source in sorted(sources):
        f = _rows_for(fetched, source)
        v = _rows_for(valid, source)
        latest = pd.to_datetime(v["observation_date"]).max().date() if not v.empty else None
        if len(f) == 0 and len(v) == 0:
            status = "empty"
        elif len(v) == 0:
            status = "gagal"
        elif len(v) < len(f):
            status = "partial"
        else:
            status = "ok"
        con.execute(
            "INSERT INTO silver.ingest_run (run_at, domain, source_system, rows_fetched, "
            "rows_valid, latest_date, status) VALUES (?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT (run_at, domain, source_system) DO UPDATE SET "
            "rows_fetched = EXCLUDED.rows_fetched, rows_valid = EXCLUDED.rows_valid, "
            "latest_date = EXCLUDED.latest_date, status = EXCLUDED.status",
            [pd.Timestamp.utcnow().floor("s").to_pydatetime(), domain, source,
             int(len(f)), int(len(v)), latest, status],
        )
        runs.append({"domain": domain, "source": source, "fetched": int(len(f)),
                     "valid": int(len(v)), "latest": latest, "status": status})
    return runs


def load_mart_inputs(con) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Live rows only when any live price exists; a seed-only warehouse still demos."""
    prices = con.execute(
        "SELECT regency_bps_code, commodity_id, observation_date, price_idr, source_system "
        "FROM silver.silver_food_prices"
    ).df()
    weather = con.execute(
        "SELECT regency_bps_code, observation_date, rainfall_mm, temp_avg_c, humidity_pct, "
        "source_system FROM silver.silver_weather_daily"
    ).df()
    if not prices.empty and prices["source_system"].ne("SEED").any():
        prices = prices[prices["source_system"].ne("SEED")]
        weather = weather[weather["source_system"].ne("SEED")]
    return prices, weather


def run(use_seed: bool = False, use_ai: bool = True) -> dict:
    # Fetch and validate before touching DuckDB: a slow source must not hold the
    # warehouse lock that Ask Data and the snapshot reader need.
    regions, catalog, aliases = read_reference_data()
    resolver = EntityResolver.from_csv(settings.ROOT / "config" / "region_mapping_seed.csv")
    commodity_ids = {
        normalize(name): int(cid)
        for name, cid in zip(catalog["commodity_name"], catalog["commodity_id"])
    }
    units = {
        int(cid): str(unit)
        for cid, unit in zip(catalog["commodity_id"], catalog["standard_unit"])
        if isinstance(unit, str)
    }

    food = pihps_rows = pd.DataFrame() if use_seed else pihps.fetch(regions)
    if food.empty and not use_seed:
        food = bapanas.fetch()

    weather = openmeteo_rows = pd.DataFrame() if use_seed else openmeteo.fetch(regions)
    nasa = pd.DataFrame()
    forecast = pd.DataFrame()
    source_checked = pd.DataFrame()
    rejected_observations: list[dict] = []
    if not use_seed:
        nasa = nasa_power.fetch(regions)
        forecast = bmkg.fetch(regions)
        observations = pd.concat([weather, nasa, forecast], ignore_index=True)
        if not observations.empty:
            observations["observation_date"] = pd.to_datetime(observations["observation_date"]).dt.date
            source_checked, rejected_observations = quality_gate.validate_weather(observations)
        # Historical estimates feed the mart. BMKG stays a labelled forecast in
        # weather_source_observations and never replaces a historical row.
        weather = _prefer_live(nasa, weather, ["regency_bps_code", "observation_date"])
        if not weather.empty:
            weather["observation_date"] = pd.to_datetime(weather["observation_date"]).dt.date

    if use_seed:
        seed_food, seed_weather = seed.generate()
        # Live rows win on duplicate keys; seed fills whatever the APIs lack.
        food = _prefer_live(seed_food, food, ["regency_bps_code", "commodity_id", "observation_date"])
        weather = _prefer_live(seed_weather, weather, ["regency_bps_code", "observation_date"])

    parquet_archiver.archive("food_prices", food)
    parquet_archiver.archive("weather", weather)

    valid_food, rejected_food = quality_gate.validate_food_prices(
        food, resolver, commodity_ids, units
    )
    valid_weather, rejected_weather = quality_gate.validate_weather(weather)
    if not use_seed and valid_food.empty and valid_weather.empty:
        raise RuntimeError("Semua sumber live gagal. Warehouse terakhir tidak diganti data sintetis.")

    pending = pd.DataFrame()
    with db.warehouse_lock:
        con = db.connect()
        try:
            db.init_schema(con)
            if use_seed and con.execute(
                "SELECT (SELECT count(*) FROM silver.silver_food_prices WHERE source_system IS DISTINCT FROM 'SEED') "
                "+ (SELECT count(*) FROM silver.silver_weather_daily WHERE source_system IS DISTINCT FROM 'SEED')"
            ).fetchone()[0]:
                raise RuntimeError(
                    "Mode seed menolak menimpa data live. Pakai NUSAPULSE_DB terpisah untuk demo."
                )
            load_reference_data(con, regions, catalog, aliases)
            if not source_checked.empty:
                db.upsert(con, "silver.weather_source_observations", source_checked,
                    ["regency_bps_code", "observation_date", "source_system", "rainfall_mm",
                     "temp_avg_c", "humidity_pct", "weather_condition_code"],
                    ["regency_bps_code", "observation_date", "source_system"])
            quality_gate.insert_quarantine(con, rejected_observations)
            _load_silver(con, valid_food, valid_weather, rejected_food + rejected_weather)

            prices, weather_silver = load_mart_inputs(con)
            mart = stats_engine.build_mart(prices, weather_silver)
            con.execute("BEGIN TRANSACTION")
            con.execute("DELETE FROM gold.fact_commodity_weather_mart")
            if not mart.empty:
                con.register("_mart", mart[MART_COLUMNS])
                con.execute(
                    "INSERT INTO gold.fact_commodity_weather_mart SELECT "
                    + ", ".join(MART_COLUMNS)
                    + " FROM _mart"
                )
                con.unregister("_mart")
            con.execute("COMMIT")
            pending = _pending_anomalies(con, use_ai)
        finally:
            con.close()

    events = _explain_rows(pending, use_ai)
    anomaly_count = int(mart["is_anomaly"].sum()) if not mart.empty else 0

    with db.warehouse_lock:
        con = db.connect()
        try:
            explained = _store_events(con, events)
            weather_fetched = pd.concat([openmeteo_rows, nasa, forecast], ignore_index=True)
            food_attempted = [] if use_seed else ["PIHPS"] + (
                ["BAPANAS"] if pihps_rows.empty else []
            )
            weather_attempted = [] if use_seed else ["OPEN_METEO", "NASA_POWER", "BMKG"]
            # Weather validity is counted per source before de-duplication.
            runs = _record_runs(con, "harga", pihps_rows, valid_food, food_attempted) + _record_runs(
                con, "cuaca",
                weather_fetched,
                source_checked if not source_checked.empty else valid_weather,
                weather_attempted,
            )
            food_latest = con.execute(
                "SELECT max(observation_date) FROM silver.silver_food_prices "
                "WHERE source_system <> 'SEED'"
            ).fetchone()[0]
        finally:
            con.close()

    # A price refresh that fetched nothing, or whose rows were all rejected,
    # must not look successful even when weather succeeded.
    if not use_seed and (pihps_rows.empty or valid_food.empty):
        status = "gagal"
    elif food_latest and food_latest < pd.Timestamp.today().date() - pd.Timedelta(days=3):
        status = "kedaluwarsa"
    else:
        status = "ok"

    summary = {
        "food_rows": len(valid_food),
        "weather_rows": len(valid_weather),
        "quarantined": len(rejected_food) + len(rejected_weather) + len(rejected_observations),
        "mart_rows": len(mart),
        "anomalies": anomaly_count,
        "explained": explained,
        "food_status": status,
        "food_latest": str(food_latest) if food_latest else None,
        "runs": runs,
    }
    notifier.send(
        f"NusaPulse ETL selesai: {summary['food_rows']} harga, "
        f"{summary['weather_rows']} cuaca, {summary['quarantined']} karantina, "
        f"{summary['anomalies']} anomali."
    )
    log.info("pipeline summary: %s", summary)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="NusaPulse daily pipeline")
    parser.add_argument("--seed", action="store_true", help="offline deterministic data")
    parser.add_argument("--no-ai", action="store_true", help="skip Gemini/news calls")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    run(use_seed=args.seed, use_ai=not args.no_ai)


if __name__ == "__main__":
    main()
