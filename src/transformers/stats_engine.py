"""FR-03 / FR-04: rolling anomaly scoring and cross-domain lag correlation."""
from __future__ import annotations

import numpy as np
import pandas as pd

from config import settings

GROUP = ["regency_bps_code", "commodity_id"]


def build_mart(prices: pd.DataFrame, weather: pd.DataFrame) -> pd.DataFrame:
    if prices.empty:
        return pd.DataFrame()

    frame = prices.copy()
    frame["observation_date"] = pd.to_datetime(frame["observation_date"])

    if not weather.empty:
        weather = weather.copy()
        weather["observation_date"] = pd.to_datetime(weather["observation_date"])
        weather = weather[
            ["regency_bps_code", "observation_date", "rainfall_mm", "temp_avg_c", "humidity_pct"]
        ]
        frame = frame.merge(weather, on=["regency_bps_code", "observation_date"], how="left")
    else:
        for column in ("rainfall_mm", "temp_avg_c", "humidity_pct"):
            frame[column] = np.nan

    frame = frame.sort_values(GROUP + ["observation_date"]).reset_index(drop=True)

    frame["price_mean_30"] = np.nan
    frame["price_std_30"] = np.nan
    frame["dod_pct"] = np.nan
    frame["wow_pct"] = np.nan
    for _, group in frame.groupby(GROUP, sort=False):
        series = group.set_index("observation_date")["price_idr"].astype(float)
        history = series.rolling("30D", closed="left", min_periods=10)
        frame.loc[group.index, "price_mean_30"] = history.mean().to_numpy()
        frame.loc[group.index, "price_std_30"] = history.std().to_numpy()
        for days, column in ((1, "dod_pct"), (7, "wow_pct")):
            previous = series.reindex(series.index - pd.Timedelta(days=days)).to_numpy()
            frame.loc[group.index, column] = (series.to_numpy() / previous - 1) * 100
    # Flat history has zero deviation, so a z-score is undefined, not zero. Such a
    # row still counts as anomalous when the price leaves the flat band with a big WoW move.
    flat_moved = frame["price_std_30"].eq(0) & frame["price_mean_30"].notna() & frame[
        "price_idr"
    ].ne(frame["price_mean_30"])
    frame["z_score"] = (frame["price_idr"] - frame["price_mean_30"]) / frame[
        "price_std_30"
    ].replace(0, np.nan)
    frame["rainfall_7d"] = np.nan
    frame["rainfall_14d"] = np.nan
    if not weather.empty:
        for code, group in weather.groupby("regency_bps_code"):
            rain = group.set_index("observation_date")["rainfall_mm"].sort_index()
            mask = frame["regency_bps_code"].eq(code)
            dates = frame.loc[mask, "observation_date"]
            for days in (7, 14):
                total = rain.rolling(f"{days}D", min_periods=days).sum()
                frame.loc[mask, f"rainfall_{days}d"] = total.reindex(dates).to_numpy()

    frame["is_anomaly"] = (
        (frame["z_score"] > settings.Z_THRESHOLD) | flat_moved
    ) & (frame["wow_pct"] >= settings.WOW_THRESHOLD)
    # JSON cannot carry inf/NaN; a flat history keeps z_score undefined.
    frame["z_score"] = frame["z_score"].replace([np.inf, -np.inf], np.nan)
    frame["anomaly_direction"] = np.where(frame["is_anomaly"], "ANOMALY_HIGH", None)
    return frame


def lag_correlation(
    rainfall: pd.Series, price: pd.Series, lags: tuple[int, ...] = settings.LAGS
) -> dict[int, float]:
    """r(k) between rainfall at t-k and price at t. Positive r => rain leads price."""
    rain = pd.Series(rainfall).astype(float).reset_index(drop=True)
    prices = pd.Series(price).astype(float).reset_index(drop=True)
    result: dict[int, float] = {}
    for lag in lags:
        shifted = rain.shift(lag)
        mask = shifted.notna() & prices.notna()
        if mask.sum() < 3 or shifted[mask].std() == 0 or prices[mask].std() == 0:
            result[lag] = 0.0
        else:
            result[lag] = float(np.corrcoef(shifted[mask], prices[mask])[0, 1])
    return result


def best_lag(correlations: dict[int, float]) -> tuple[int, float]:
    lag = max(correlations, key=lambda k: abs(correlations[k]))
    return lag, correlations[lag]
