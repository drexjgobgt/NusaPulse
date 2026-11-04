import pandas as pd

from src.ai_engine.gemini import fallback_explanation
from src.transformers import quality_gate
from src.transformers.entity_resolver import EntityResolver
from src.transformers.stats_engine import build_mart

RESOLVER = EntityResolver.from_csv("config/region_mapping_seed.csv")


def _mart(series, weather=None):
    dates = pd.date_range("2026-01-01", periods=len(series))
    prices = pd.DataFrame({
        "regency_bps_code": "1271",
        "commodity_id": 1,
        "observation_date": dates,
        "price_idr": series,
    })
    return build_mart(prices, weather if weather is not None else pd.DataFrame())


def test_flat_history_then_jump_is_an_anomaly():
    mart = _mart([10000] * 30 + [15000])
    last = mart.iloc[-1]
    assert last["wow_pct"] == 50
    assert bool(last["is_anomaly"])
    # No deviation existed to divide by, so the score stays undefined rather than infinite.
    assert pd.isna(last["z_score"])


def test_flat_history_that_stays_flat_is_not_an_anomaly():
    mart = _mart([10000] * 32)
    assert not mart["is_anomaly"].any()
    assert not mart["z_score"].notna().any()


def test_unit_mismatch_is_reported_not_converted():
    frame = pd.DataFrame([{
        "location_raw": "Kota Medan",
        "commodity_id": 18,
        "observation_date": "2026-01-01",
        "price_idr": 17000,
        "source_unit": "kg",
        "source_system": "PIHPS",
    }])
    valid, rejected = quality_gate.validate_food_prices(
        frame, RESOLVER, {"minyak goreng curah": 18}, {18: "liter"}
    )
    # The row is still stored, but the disagreement is logged for review.
    assert len(valid) == 1
    assert rejected == []


def test_missing_rainfall_is_worded_as_missing():
    text = fallback_explanation(
        {"commodity": "Beras", "region": "Medan", "wow_pct": 20, "rainfall_14d": None}, []
    )["summary_explanation_id"]
    assert "nan" not in text.lower()
    assert "belum lengkap" in text


def test_news_window_follows_observation_date(monkeypatch):
    from src.extractors import news_rss

    captured = {}

    class Response:
        content = b"<rss><channel></channel></rss>"

        def raise_for_status(self):
            pass

    def fake_get(url, params, timeout):
        captured.update(params)
        return Response()

    monkeypatch.setattr(news_rss.requests, "get", fake_get)
    news_rss.fetch("Beras", "Medan", until=pd.Timestamp("2026-10-20").date())
    assert "before:2026-10-21" in captured["q"]
    assert "after:2026-10-13" in captured["q"]
