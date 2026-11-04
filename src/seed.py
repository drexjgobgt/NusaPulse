"""Deterministic demo data so the pipeline runs without live government APIs.

shortcut: synthetic prices, swap for Bapanas PIHPS once its public API is reachable.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from config import settings

ANOMALY_SPIKES = [  # (regency_bps_code, commodity_id, days_ago, multiplier)
    ("1271", 3, 5, 1.28),
    ("3509", 4, 12, 1.34),
    ("3578", 5, 20, 1.22),
]


def generate(days: int = 120, rng_seed: int = 42) -> tuple[pd.DataFrame, pd.DataFrame]:
    regions = pd.read_csv(settings.ROOT / "config" / "regions_seed.csv", dtype={"regency_bps_code": str})
    commodities = pd.read_csv(settings.ROOT / "config" / "commodities_seed.csv")
    rng = np.random.default_rng(rng_seed)
    dates = pd.date_range(end=pd.Timestamp.today().normalize(), periods=days, freq="D")
    steps = np.arange(days)

    weather_rows, price_rows = [], []
    for index, region in regions.iterrows():
        phase = index * 0.7
        season = 9 + 5 * np.sin(2 * np.pi * steps / 120 + phase)
        rainfall = np.clip(rng.gamma(shape=2.0, scale=season / 2.0, size=days), 0, 200)
        temperature = np.clip(
            26 + 3 * np.sin(2 * np.pi * steps / 365 + phase) + rng.normal(0, 0.8, days),
            settings.TEMP_MIN,
            settings.TEMP_MAX,
        )
        humidity = np.clip(78 + rng.normal(0, 4, days), 55, 100)

        for date, rain, temp, hum in zip(dates, rainfall, temperature, humidity):
            weather_rows.append(
                {
                    "regency_bps_code": region["regency_bps_code"],
                    "observation_date": date.date(),
                    "rainfall_mm": round(float(rain), 2),
                    "temp_avg_c": round(float(temp), 2),
                    "humidity_pct": round(float(hum), 2),
                    "weather_condition_code": "RAIN" if rain > 20 else "CLOUDY",
                    "source_system": "SEED",
                }
            )

        rain_14d = pd.Series(rainfall).rolling(14, min_periods=1).sum().to_numpy()
        excess = np.clip(rain_14d - np.percentile(rain_14d, 60), 0, None)
        trend = np.linspace(0, 0.06, days)
        noise = rng.normal(0, 0.012, days)

        for _, commodity in commodities.iterrows():
            base = commodity["base_price"] * region["price_multiplier"]
            price = base * (1 + trend + 0.0015 * excess + noise)
            series = pd.Series(price, index=dates)
            for code, commodity_id, days_ago, multiplier in ANOMALY_SPIKES:
                if code == region["regency_bps_code"] and commodity_id == commodity["commodity_id"]:
                    series.iloc[-days_ago] *= multiplier
            for date, value in series.items():
                price_rows.append(
                    {
                        "location_raw": region["regency_name"],
                        "regency_bps_code": region["regency_bps_code"],
                        "commodity_id": int(commodity["commodity_id"]),
                        "observation_date": date.date(),
                        "price_idr": round(float(value) / 100) * 100,
                        "source_system": "SEED",
                    }
                )

    return pd.DataFrame(price_rows), pd.DataFrame(weather_rows)
