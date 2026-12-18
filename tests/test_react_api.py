from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from src.api import due, records, refresh_status
from src.extractors.nasa_power import parse
from src.transformers.stats_engine import build_mart
from fastapi.testclient import TestClient
from src import api


def test_refresh_uses_last_success_not_last_price_date():
    previous = refresh_status["last_success"]
    try:
        refresh_status["last_success"] = "2026-11-04T06:31:00+07:00"
        assert not due(datetime(2026, 11, 4, 12, tzinfo=ZoneInfo("Asia/Jakarta")))
        assert due(datetime(2026, 11, 5, 7, tzinfo=ZoneInfo("Asia/Jakarta")))
    finally:
        refresh_status["last_success"] = previous


def test_nasa_missing_sentinel_is_not_weather():
    result = parse({"properties": {"parameter": {
        "PRECTOTCORR": {"20261001": 8, "20261002": -999},
        "T2M": {"20261001": 27}, "RH2M": {"20261001": 80},
    }}}, "3273")
    assert len(result) == 1
    assert result[0]["source_system"] == "NASA_POWER"


def test_calendar_wow_and_rainfall_not_multiplied_by_commodities():
    dates = pd.date_range("2026-01-01", periods=15)
    weather = pd.DataFrame({"regency_bps_code": "1271", "observation_date": dates,
        "rainfall_mm": 10, "temp_avg_c": 28, "humidity_pct": 80})
    prices = pd.concat([pd.DataFrame({"regency_bps_code": "1271", "commodity_id": cid,
        "observation_date": dates, "price_idr": range(10000, 10015)}) for cid in (1, 2)])
    mart = build_mart(prices, weather)
    last = mart.groupby("commodity_id").tail(1)
    assert list(last["rainfall_7d"]) == [70, 70]
    assert list(last["rainfall_14d"]) == [140, 140]
    sparse = prices[~prices.observation_date.eq(pd.Timestamp("2026-01-08"))]
    mart = build_mart(sparse, weather)
    assert mart.loc[mart.observation_date.eq(pd.Timestamp("2026-01-15")), "wow_pct"].isna().all()


def test_json_has_null_not_nan():
    assert records(pd.DataFrame({"x": [float("nan")]})) == [{"x": None}]


def test_api_validation_and_cross_origin_writes(monkeypatch):
    monkeypatch.setattr(api.settings, "GEMINI_API_KEY", "")
    client = TestClient(api.app)
    assert client.post("/api/ask", json={"question": ""}).status_code == 422
    assert client.post("/api/refresh", headers={"Origin": "https://untrusted.example"}).status_code == 403
    assert client.get("/api/not-a-route").status_code == 404
    assert client.get("/api").status_code == 404
    # Same-host origin on a non-default port and loopback dev origins are allowed.
    same_host = TestClient(api.app, base_url="http://localhost:8080")
    assert same_host.post(
        "/api/ask", json={"question": "tes"}, headers={"Origin": "http://localhost:8080"}
    ).status_code == 503
    assert client.post(
        "/api/ask", json={"question": "tes"}, headers={"Origin": "http://localhost:5174"}
    ).status_code == 503


def test_refresh_marks_failed_price_source_even_when_weather_succeeded(monkeypatch, tmp_path):
    from src import pipeline

    previous = dict(api.refresh_status)
    monkeypatch.setattr(api, "STATUS_FILE", tmp_path / "refresh_status.json")
    monkeypatch.setattr(pipeline, "run", lambda **_: {"food_status": "gagal", "food_latest": "2026-10-01"})
    monkeypatch.setattr(api, "load_snapshot", lambda: {"prices": []})
    try:
        api.refresh()
        assert api.refresh_status["last_error"]  # a "success" must not hide a dead price feed
        assert api.refresh_status["food_status"] == "gagal"
        assert api.refresh_status["last_success"] is None
    finally:
        api.refresh_status.clear()
        api.refresh_status.update(previous)


def test_snapshot_has_no_credentials(monkeypatch):
    monkeypatch.setattr(api, "snapshot", {"prices": [], "events": []})
    monkeypatch.setattr(api, "_db_stamp", lambda: None)
    monkeypatch.setattr(api, "snapshot_db_stamp", None)
    response = TestClient(api.app).get("/api/dashboard")
    assert response.status_code == 200
    assert "GEMINI_API_KEY" not in response.text


def test_landing_summary_is_small_and_counts_real_rows(monkeypatch):
    monkeypatch.setattr(api, "_db_stamp", lambda: None)
    monkeypatch.setattr(api, "snapshot_db_stamp", None)
    monkeypatch.setattr(api, "snapshot", {
        "prices": [
            {"regency_name": "Kota Medan", "commodity_name": "Beras", "is_anomaly": True,
             "observation_date": "2026-01-02", "price_idr": 13000, "standard_unit": "kg",
             "wow_pct": 20.0, "price_source": "PIHPS"},
            {"regency_name": "Kota Medan", "commodity_name": "Beras", "is_anomaly": False,
             "observation_date": "2026-01-01", "price_idr": 12000, "standard_unit": "kg",
             "wow_pct": 1.0, "price_source": "PIHPS"},
        ],
        "events": [{"summary_explanation_id": "x", "ai_provider": "gemini"}],
        "coverage": {"latest_date": "2026-01-02"}, "food_status": "ok",
    })
    body = TestClient(api.app).get("/api/summary").json()
    assert body["observations"] == 2
    assert body["anomalies"] == 1
    assert body["top"][0]["commodity"] == "Beras"
    assert body["ai_event"]["provider"] == "gemini"
    # The landing page must never receive the full 6 MB price history.
    assert "prices" not in body


def test_summary_excludes_seed_rows(monkeypatch):
    monkeypatch.setattr(api, "_db_stamp", lambda: None)
    monkeypatch.setattr(api, "snapshot_db_stamp", None)
    monkeypatch.setattr(api, "snapshot", {
        "prices": [{
            "regency_name": "Kota Medan", "commodity_name": "Beras", "is_anomaly": True,
            "observation_date": "2026-01-02", "price_idr": 13000, "standard_unit": "kg",
            "wow_pct": 20.0, "price_source": "SEED",
        }],
        "events": [{"summary_explanation_id": "x", "ai_provider": "gemini"}],
        "coverage": {"latest_date": "2026-01-02"}, "food_status": "kedaluwarsa",
    })
    body = TestClient(api.app).get("/api/summary").json()
    assert body["observations"] == 0
    assert body["anomalies"] == 0
    assert body["top"] == []
    assert body["ai_event"] is None


def test_version_reloads_snapshot_when_db_is_filled_externally(tmp_path, monkeypatch):
    import pandas as pd

    from src import pipeline

    monkeypatch.setattr(api.settings, "DB_PATH", tmp_path / "fresh.duckdb")
    monkeypatch.setattr(api, "snapshot", {"generated_at": "awal", "prices": []})
    monkeypatch.setattr(api, "snapshot_db_stamp", None)
    monkeypatch.setattr(api.settings, "BRONZE_DIR", tmp_path / "bronze")
    monkeypatch.setattr(pipeline.notifier, "send", lambda *_: None)
    monkeypatch.setattr(pipeline.pihps, "fetch", lambda regions: pd.DataFrame([{
        "location_raw": "Kota Medan", "commodity_id": 1,
        "observation_date": pd.Timestamp.today().normalize().date(),
        "price_idr": 12000, "source_unit": "kg", "source_system": "PIHPS",
    }]))
    monkeypatch.setattr(pipeline.openmeteo, "fetch", lambda regions: pd.DataFrame())
    monkeypatch.setattr(pipeline.nasa_power, "fetch", lambda regions: pd.DataFrame())
    monkeypatch.setattr(pipeline.bmkg, "fetch", lambda regions: pd.DataFrame())
    pipeline.run(use_seed=False, use_ai=False)

    client = TestClient(api.app)
    version = client.get("/api/version").json()
    assert version["generated_at"] != "awal"
    summary = client.get("/api/summary").json()
    assert summary["observations"] == 1
    assert summary["top"] == []
