import numpy as np
import pandas as pd

from src.transformers.stats_engine import best_lag, build_mart, lag_correlation


def _prices(series):
    dates = pd.date_range("2026-01-01", periods=len(series), freq="D")
    return pd.DataFrame(
        {
            "regency_bps_code": "1271",
            "commodity_id": 3,
            "observation_date": dates,
            "price_idr": series,
        }
    )


def test_spike_is_flagged_as_anomaly():
    base = 10000 + np.tile([0, 40, 80], 14)[:40]
    series = np.append(base, 15000)  # +~48% WoW, far outside the 30-day band
    mart = build_mart(_prices(series), pd.DataFrame())
    assert bool(mart.iloc[-1]["is_anomaly"])
    assert mart.iloc[-1]["z_score"] > 2.5


def test_flat_series_has_no_anomaly():
    mart = build_mart(_prices(np.full(40, 10000.0)), pd.DataFrame())
    assert not mart["is_anomaly"].any()


def test_lag_correlation_finds_lead_time():
    rng = np.random.default_rng(7)
    rain = rng.gamma(2, 5, 120)
    price = np.roll(rain, 3) * 100 + rng.normal(0, 20, 120)
    correlations = lag_correlation(pd.Series(rain), pd.Series(price))
    assert best_lag(correlations)[0] == 3
    assert correlations[3] > 0.9
