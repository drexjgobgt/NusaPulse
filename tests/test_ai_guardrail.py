import duckdb
import pandas as pd
import pytest

from config import settings
from src import db, pipeline
from src.ai_engine import gemini
from src.ai_engine.gemini import is_read_only


def test_select_is_allowed():
    assert is_read_only("SELECT * FROM gold.fact_commodity_weather_mart")
    assert is_read_only("WITH x AS (SELECT 1) SELECT * FROM x")


def test_writes_and_stacked_statements_are_rejected():
    assert not is_read_only("DELETE FROM gold.fact_anomaly_events")
    assert not is_read_only("SELECT 1; DROP TABLE gold.fact_anomaly_events")
    assert not is_read_only("CREATE TABLE x (a INT)")
    assert not is_read_only("PRAGMA database_list")


CONTEXT = {
    "commodity": "Beras", "region": "Kota Medan", "observation_date": "2026-01-01",
    "price_idr": 15000, "wow_pct": 20.0, "z_score": 3.0, "rainfall_14d": 10.0,
}


def test_valid_gemini_json_is_returned(monkeypatch):
    monkeypatch.setattr(gemini.settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(gemini, "_generate", lambda *a, **k: (
        '{"root_cause_category": "CUACA_EKSTREM", "confidence_score": 0.8, '
        '"summary_explanation_id": "ringkasan", "recommended_action": "pantau"}'
    ))
    explanation, provider = gemini.explain(CONTEXT, [])
    assert provider == "gemini"
    assert explanation["root_cause_category"] == "CUACA_EKSTREM"
    assert explanation["confidence_score"] == 0.8


@pytest.mark.parametrize("raw", [
    '{"root_cause_category": "CUACA_EKSTREM", "confidence_score": null, '
    '"summary_explanation_id": "x", "recommended_action": "y"}',
    '["bukan objek"]',
    '{"root_cause_category": "CUACA_EKSTREM", "confidence_score": "bukan angka", '
    '"summary_explanation_id": "x", "recommended_action": "y"}',
])
def test_malformed_gemini_json_falls_back(monkeypatch, raw):
    monkeypatch.setattr(gemini.settings, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(gemini, "_generate", lambda *a, **k: raw)
    explanation, provider = gemini.explain(CONTEXT, [])
    assert provider == "rule-based-fallback"
    assert explanation["root_cause_category"] == "TIDAK_DIKETAHUI"


def test_store_events_tolerates_null_confidence():
    con = duckdb.connect(":memory:")
    con.execute((settings.ROOT / "sql" / "01_init_schema.sql").read_text(encoding="utf-8"))
    events = [{
        "event_id": "e1", "observation_date": pd.Timestamp("2026-01-01").date(),
        "regency_bps_code": "1271", "commodity_id": 1, "z_score": 3.0, "wow_pct": 20.0,
        "explanation": {
            "root_cause_category": "CUACA_EKSTREM", "confidence_score": None,
            "summary_explanation_id": "x", "recommended_action": "y",
        },
        "news": [], "provider": "gemini",
    }]
    assert pipeline._store_events(con, events) == 1
    assert con.execute("SELECT confidence_score FROM gold.fact_anomaly_events").fetchone()[0] == 0.0


def test_isolated_query_only_sees_gold_and_caps_rows(tmp_path, monkeypatch):
    from src import api

    monkeypatch.setattr(settings, "DB_PATH", tmp_path / "ask.duckdb")
    with db.connect() as con:
        db.init_schema(con)

    monkeypatch.setattr(gemini, "_generate", lambda *a, **k: "SELECT * FROM gold.dim_date")
    result = api.isolated_query("tanggal apa saja?")
    assert result["sql"] == "SELECT * FROM gold.dim_date"
    assert len(result["rows"]) == 200
    assert "date_key" in result["columns"]

    monkeypatch.setattr(gemini, "_generate", lambda *a, **k: "SELECT * FROM silver.silver_food_prices")
    with pytest.raises(Exception):
        api.isolated_query("baca silver")

    monkeypatch.setattr(gemini, "_generate", lambda *a, **k: "DELETE FROM gold.dim_date")
    with pytest.raises(ValueError):
        api.isolated_query("hapus")
