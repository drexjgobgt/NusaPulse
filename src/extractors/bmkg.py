"""BMKG open forecast API -> daily weather rows.

Forecast only (today + 3 days); historical weather still comes from seed/archive.
"""
from __future__ import annotations

import logging

import pandas as pd
import requests

from config import settings

log = logging.getLogger(__name__)


def fetch(regions: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for region in regions.dropna(subset=["bmkg_adm4_code"]).itertuples():
        try:
            response = requests.get(
                settings.BMKG_URL,
                params={"adm4": region.bmkg_adm4_code},
                timeout=20,
            )
            if response.status_code != 200:
                continue
            payload = response.json()
        except (requests.RequestException, ValueError):
            continue

        try:
            for block in payload.get("data", []):
                for day in block.get("cuaca", []):
                    frame = pd.DataFrame(day)
                    if frame.empty:
                        continue
                    frame["datetime"] = pd.to_datetime(frame["datetime"], errors="coerce", utc=True)
                    frame = frame.dropna(subset=["datetime"]).copy()
                    frame["local_date"] = (
                        frame["datetime"].dt.tz_convert("Asia/Jakarta").dt.date
                    )
                    grouped = frame.groupby("local_date").agg(
                        rainfall_mm=("tp", "sum"),
                        temp_avg_c=("t", "mean"),
                        humidity_pct=("hu", "mean"),
                    )
                    for date, values in grouped.iterrows():
                        rows.append(
                            {
                                "regency_bps_code": region.regency_bps_code,
                                "observation_date": date,
                                "rainfall_mm": round(float(values["rainfall_mm"]), 2),
                                "temp_avg_c": round(float(values["temp_avg_c"]), 2),
                                "humidity_pct": round(float(values["humidity_pct"]), 2),
                                "weather_condition_code": "FORECAST",
                                "source_system": "BMKG",
                            }
                        )
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            log.warning("BMKG %s parse failed: %s", region.regency_name, exc)
    return pd.DataFrame(rows)
