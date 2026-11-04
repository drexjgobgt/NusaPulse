"""FR-02: validate rows and quarantine bad ones instead of crashing the pipeline."""
from __future__ import annotations

import json
import logging
from typing import Iterable

import pandas as pd

from config import settings
from src.transformers.entity_resolver import EntityResolver, normalize

log = logging.getLogger(__name__)


def _bad(source: str, record: dict, rule: str) -> dict:
    return {
        "source_system": source,
        "raw_record": json.dumps(record, default=str),
        "error_rule_violated": rule,
    }


def _as_int(value) -> int | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return int(number) if number.is_integer() else None


def validate_food_prices(
    frame: pd.DataFrame,
    resolver: EntityResolver,
    commodity_ids: dict[str, int],
    units: dict[int, str] | None = None,
) -> tuple[pd.DataFrame, list[dict]]:
    valid, rejected = [], []
    units = units or {}
    known_commodities = set(commodity_ids.values())
    mismatched: set[str] = set()
    for record in frame.to_dict("records"):
        rules = []
        code = record.get("regency_bps_code") or resolver.resolve(
            record.get("location_raw", "")
        )
        if not code or code not in resolver.codes:
            rules.append("UNMAPPED_REGION")

        commodity_id = _as_int(record.get("commodity_id"))
        if commodity_id is None:
            commodity_id = commodity_ids.get(normalize(record.get("commodity_name", "")))
        if commodity_id is None or commodity_id not in known_commodities:
            rules.append("UNKNOWN_COMMODITY")

        # A unit disagreement is reported, not silently converted: kg and litre are not interchangeable.
        source_unit = record.get("source_unit")
        expected_unit = units.get(commodity_id) if commodity_id is not None else None
        if source_unit and expected_unit and source_unit != expected_unit:
            mismatched.add(f"{commodity_id}: katalog {expected_unit}, sumber {source_unit}")

        try:
            price = float(record.get("price_idr"))
        except (TypeError, ValueError):
            price = None
        if price is None or not settings.PRICE_MIN <= price <= settings.PRICE_MAX:
            rules.append("PRICE_OUT_OF_RANGE")

        date = pd.to_datetime(record.get("observation_date"), errors="coerce")
        if pd.isna(date):
            rules.append("BAD_DATE")

        if rules:
            rejected.append(_bad(record.get("source_system", "BAPANAS"), record, ",".join(rules)))
            continue

        valid.append(
            {
                "regency_bps_code": code,
                "commodity_id": int(commodity_id),
                "observation_date": date.date(),
                "price_idr": round(price, 2),
                "is_interpolated": bool(record.get("is_interpolated", False)),
                "source_system": record.get("source_system", "BAPANAS"),
                "source_unit": source_unit,
            }
        )
    if mismatched:
        log.warning("unit mismatch between catalog and source: %s", "; ".join(sorted(mismatched)))
    return pd.DataFrame(valid), rejected


def validate_weather(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[dict]]:
    valid, rejected = [], []
    for record in frame.to_dict("records"):
        rules = []
        if not record.get("regency_bps_code"):
            rules.append("UNMAPPED_REGION")

        rain = pd.to_numeric(record.get("rainfall_mm"), errors="coerce")
        if pd.isna(rain) or not 0 <= rain <= settings.RAIN_MAX:
            rules.append("RAINFALL_OUT_OF_RANGE")

        temp = pd.to_numeric(record.get("temp_avg_c"), errors="coerce")
        if pd.isna(temp) or not settings.TEMP_MIN <= temp <= settings.TEMP_MAX:
            rules.append("TEMPERATURE_OUT_OF_RANGE")

        humidity = pd.to_numeric(record.get("humidity_pct"), errors="coerce")
        if not pd.isna(humidity) and not 0 <= humidity <= 100:
            rules.append("HUMIDITY_OUT_OF_RANGE")

        date = pd.to_datetime(record.get("observation_date"), errors="coerce")
        if pd.isna(date):
            rules.append("BAD_DATE")

        if rules:
            rejected.append(_bad(record.get("source_system", "BMKG"), record, ",".join(rules)))
            continue

        valid.append(
            {
                "regency_bps_code": record["regency_bps_code"],
                "observation_date": date.date(),
                "rainfall_mm": round(float(rain), 2),
                "temp_avg_c": round(float(temp), 2),
                "humidity_pct": humidity,
                "weather_condition_code": record.get("weather_condition_code"),
                "source_system": record.get("source_system", "BMKG"),
            }
        )
    return pd.DataFrame(valid), rejected


def insert_quarantine(con, rejected: Iterable[dict]) -> int:
    rows = [
        (r["source_system"], r["raw_record"], r["error_rule_violated"]) for r in rejected
    ]
    if not rows:
        return 0
    con.executemany(
        "INSERT INTO silver.quarantine_dead_letter "
        "(source_system, raw_record, error_rule_violated) VALUES (?, CAST(? AS JSON), ?)",
        rows,
    )
    return len(rows)
