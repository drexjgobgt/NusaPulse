"""Open-Meteo daily rainfall/temperature/humidity, free and keyless.

Provides the 90-day history that BMKG's forecast endpoint does not expose.
"""
from __future__ import annotations

import logging

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

log = logging.getLogger(__name__)
URL = "https://api.open-meteo.com/v1/forecast"

_session = requests.Session()
_session.mount(
    "https://",
    HTTPAdapter(max_retries=Retry(total=2, backoff_factor=0.5, status_forcelist=[429, 500, 502, 503, 504])),
)


def fetch(regions: pd.DataFrame, past_days: int = 90) -> pd.DataFrame:
    rows = []
    for region in regions.itertuples():
        try:
            response = _session.get(
                URL,
                params={
                    "latitude": region.latitude,
                    "longitude": region.longitude,
                    "past_days": past_days,
                    # History only: a forecast must never enter silver_weather_daily
                    # and be paired with a price as if it were an observation.
                    "forecast_days": 0,
                    "daily": "precipitation_sum,temperature_2m_mean,relative_humidity_2m_mean",
                    "timezone": "Asia/Jakarta",
                },
                timeout=30,
            )
            response.raise_for_status()
            daily = response.json()["daily"]
        except (requests.RequestException, KeyError, ValueError) as exc:
            log.warning("Open-Meteo %s failed: %s", region.regency_name, exc)
            continue

        try:
            frame = pd.DataFrame(daily).dropna(
                subset=["precipitation_sum", "temperature_2m_mean"]
            )
            for point in frame.itertuples():
                rows.append(
                    {
                        "regency_bps_code": region.regency_bps_code,
                        "observation_date": point.time,
                        "rainfall_mm": round(float(point.precipitation_sum), 2),
                        "temp_avg_c": round(float(point.temperature_2m_mean), 2),
                        "humidity_pct": None
                        if pd.isna(point.relative_humidity_2m_mean)
                        else round(float(point.relative_humidity_2m_mean), 2),
                        "weather_condition_code": "MODEL_ESTIMATE",
                        "source_system": "OPEN_METEO",
                    }
                )
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            log.warning("Open-Meteo %s parse failed: %s", region.regency_name, exc)
    return pd.DataFrame(rows)
