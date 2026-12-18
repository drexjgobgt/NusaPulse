"""Regressions for the audit: empty sources, failed refresh scheduling, forecast mixing."""
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest

from config import settings
from src import api, db, pipeline
from src.transformers.entity_resolver import EntityResolver
from src.transformers.quality_gate import validate_food_prices, validate_weather


@pytest.fixture
def warehouse(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DB_PATH", tmp_path / "audit.duckdb")
    monkeypatch.setattr(settings, "BRONZE_DIR", tmp_path / "bronze")
    monkeypatch.setattr(pipeline.notifier, "send", lambda *_: None)
    return tmp_path


def test_seed_pipeline_completes_and_writes_mart(warehouse):
    summary = pipeline.run(use_seed=True, use_ai=False)
    assert summary["mart_rows"] > 0
    with db.connect(read_only=True) as con:
        assert con.execute("SELECT count(*) FROM gold.fact_commodity_weather_mart").fetchone()[0] > 0


def test_empty_source_is_recorded_as_empty_attempt(warehouse):
    with db.connect() as con:
        db.init_schema(con)
    empty = pd.DataFrame()
    with db.connect() as con:
        runs = pipeline._record_runs(con, "harga", empty, empty, ["PIHPS"])
    assert runs == [{"domain": "harga", "source": "PIHPS", "fetched": 0,
                     "valid": 0, "latest": None, "status": "empty"}]


def test_all_rejected_source_is_marked_failed(warehouse):
    fetched = pd.DataFrame([{"source_system": "PIHPS", "observation_date": "2026-01-01"}])
    with db.connect() as con:
        db.init_schema(con)
        runs = pipeline._record_runs(con, "harga", fetched, pd.DataFrame(), ["PIHPS"])
    assert runs[0]["status"] == "gagal"


def test_seed_run_does_not_record_seed_ingest_runs(warehouse):
    summary = pipeline.run(use_seed=True, use_ai=False)
    assert summary["runs"] == []
    with db.connect(read_only=True) as con:
        assert con.execute(
            "SELECT count(*) FROM silver.ingest_run WHERE source_system = 'SEED'"
        ).fetchone()[0] == 0


def test_seed_run_refuses_to_overwrite_live_rows(warehouse):
    today = pd.Timestamp.today().normalize().date()
    live = pd.DataFrame([{
        "location_raw": "Kota Medan", "commodity_id": 1, "observation_date": today,
        "price_idr": 12000, "source_unit": "kg", "source_system": "PIHPS",
    }])
    with patch.object(pipeline.pihps, "fetch", return_value=live), \
         patch.object(pipeline.openmeteo, "fetch", return_value=pd.DataFrame()), \
         patch.object(pipeline.nasa_power, "fetch", return_value=pd.DataFrame()), \
         patch.object(pipeline.bmkg, "fetch", return_value=pd.DataFrame()):
        pipeline.run(use_seed=False, use_ai=False)
    with pytest.raises(RuntimeError):
        pipeline.run(use_seed=True, use_ai=False)
    with db.connect(read_only=True) as con:
        assert con.execute(
            "SELECT count(*) FROM silver.silver_food_prices WHERE source_system = 'PIHPS'"
        ).fetchone()[0] == 1
        assert con.execute(
            "SELECT count(*) FROM silver.silver_food_prices WHERE source_system = 'SEED'"
        ).fetchone()[0] == 0


def test_forecast_never_enters_historical_weather(warehouse):
    today = pd.Timestamp.today().normalize().date()
    price = pd.DataFrame([{
        "location_raw": "Kota Medan", "commodity_id": 1, "observation_date": today,
        "price_idr": 12000, "source_system": "PIHPS", "source_unit": "kg",
    }])
    forecast = pd.DataFrame([{
        "regency_bps_code": "1271", "observation_date": today, "rainfall_mm": 4.0,
        "temp_avg_c": 28.0, "humidity_pct": 80.0,
        "weather_condition_code": "FORECAST", "source_system": "BMKG",
    }])
    with patch.object(pipeline.pihps, "fetch", return_value=price), \
         patch.object(pipeline.openmeteo, "fetch", return_value=pd.DataFrame()), \
         patch.object(pipeline.nasa_power, "fetch", return_value=pd.DataFrame()), \
         patch.object(pipeline.bmkg, "fetch", return_value=forecast):
        pipeline.run(use_seed=False, use_ai=False)
    with db.connect(read_only=True) as con:
        assert con.execute("SELECT count(*) FROM silver.silver_weather_daily").fetchone()[0] == 0
        assert con.execute(
            "SELECT count(*) FROM silver.weather_source_observations WHERE source_system='BMKG'"
        ).fetchone()[0] == 1


def test_failed_price_refresh_stays_due(warehouse, monkeypatch):
    previous = dict(api.refresh_status)
    monkeypatch.setattr(api, "STATUS_FILE", warehouse / "refresh_status.json")
    monkeypatch.setattr(api, "load_snapshot", lambda: {})
    monkeypatch.setattr(api.pipeline, "run", lambda **_: {
        "food_status": "gagal", "food_latest": "2026-10-01",
    })
    try:
        api.refresh_status.clear()
        api.refresh_status.update(running=False, last_success=None, last_error=None)
        api.refresh()
        assert api.refresh_status["food_status"] == "gagal"
        assert api.refresh_status["last_success"] is None
        assert api.refresh_status["running"] is False
        # A failed run must be retried, not treated as the day's success.
        assert api.due(datetime.now(api.WIB) + timedelta(minutes=16))
    finally:
        api.refresh_status.clear()
        api.refresh_status.update(previous)


def test_changed_numbers_make_an_event_pending_again(warehouse):
    dates = pd.date_range("2026-01-01", periods=31)
    prices = pd.DataFrame({
        "regency_bps_code": "1271", "commodity_id": 1,
        "observation_date": dates, "price_idr": [10000] * 30 + [15000],
        "source_system": ["PIHPS"] * 31,
    })
    from src.transformers.stats_engine import build_mart
    mart = build_mart(prices, pd.DataFrame())
    with db.connect() as con:
        db.init_schema(con)
        regions, catalog, aliases = pipeline.read_reference_data()
        pipeline.load_reference_data(con, regions, catalog, aliases)
        con.register("_mart", mart[pipeline.MART_COLUMNS])
        con.execute("INSERT INTO gold.fact_commodity_weather_mart SELECT "
                    + ", ".join(pipeline.MART_COLUMNS) + " FROM _mart")
        con.unregister("_mart")
        assert len(pipeline._pending_anomalies(con, False)) == 1
        pipeline._store_events(con, pipeline._explain_rows(pipeline._pending_anomalies(con, False), False))
        assert pipeline._pending_anomalies(con, False).empty
        con.execute("UPDATE gold.fact_commodity_weather_mart SET wow_pct = wow_pct + 10")
        assert len(pipeline._pending_anomalies(con, False)) == 1


def test_live_mart_ignores_seed_history(warehouse):
    """One live price plus a long synthetic history must not produce a live anomaly."""
    seed_food = pd.DataFrame({
        "regency_bps_code": "1271", "commodity_id": 1,
        "observation_date": pd.date_range(end=pd.Timestamp.today().normalize(), periods=30),
        "price_idr": 10000.0, "source_system": "SEED", "is_interpolated": False,
        "source_unit": "kg",
    })
    today = pd.Timestamp.today().normalize().date()
    live = pd.DataFrame([{
        "regency_bps_code": "1271", "commodity_id": 1, "observation_date": today,
        "price_idr": 15000.0, "source_system": "PIHPS", "source_unit": "kg",
        "is_interpolated": False,
    }])
    with db.connect() as con:
        db.init_schema(con)
        regions, catalog, aliases = pipeline.read_reference_data()
        pipeline.load_reference_data(con, regions, catalog, aliases)
        pipeline._load_silver(con, pd.concat([seed_food, live], ignore_index=True), pd.DataFrame(), [])
    with patch.object(pipeline.pihps, "fetch", return_value=live), \
         patch.object(pipeline.openmeteo, "fetch", return_value=pd.DataFrame()), \
         patch.object(pipeline.nasa_power, "fetch", return_value=pd.DataFrame()), \
         patch.object(pipeline.bmkg, "fetch", return_value=pd.DataFrame()):
        pipeline.run(use_seed=False, use_ai=False)
    with db.connect(read_only=True) as con:
        rows = con.execute("SELECT count(*), sum(is_anomaly::INT) FROM gold.fact_commodity_weather_mart").fetchone()
    assert rows == (1, 0)


def test_unknown_ids_and_humidity_are_quarantined():
    resolver = EntityResolver({"Kota Medan": "1271"})
    rows = pd.DataFrame([
        {"regency_bps_code": "NOT_A_REGION", "commodity_id": 999,
         "price_idr": 12000, "observation_date": "2026-11-01"},
        {"regency_bps_code": "1271", "commodity_id": float("nan"),
         "price_idr": 12000, "observation_date": "2026-11-01"},
    ])
    valid, rejected = validate_food_prices(rows, resolver, {"beras": 1}, {1: "kg"})
    assert valid.empty
    assert {rule for item in rejected for rule in item["error_rule_violated"].split(",")} >= {
        "UNMAPPED_REGION", "UNKNOWN_COMMODITY",
    }

    bad_weather = pd.DataFrame([{
        "regency_bps_code": "1271", "observation_date": "2026-11-01",
        "rainfall_mm": 4, "temp_avg_c": 28, "humidity_pct": 120,
    }])
    valid_weather, rejected_weather = validate_weather(bad_weather)
    assert valid_weather.empty
    assert rejected_weather[0]["error_rule_violated"] == "HUMIDITY_OUT_OF_RANGE"
