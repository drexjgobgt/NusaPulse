"""NASA POWER gridded daily meteorology for independent weather comparison."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import logging

import pandas as pd
import requests

log = logging.getLogger(__name__)
URL = "https://power.larc.nasa.gov/api/temporal/daily/point"


def parse(payload, code):
    parameters = payload.get("properties", {}).get("parameter", {})
    rows = []
    for day, rain in parameters.get("PRECTOTCORR", {}).items():
        temp = parameters.get("T2M", {}).get(day, -999)
        humidity = parameters.get("RH2M", {}).get(day, -999)
        if rain is None or rain < 0 or temp == -999 or humidity == -999:
            continue
        rows.append({
            "regency_bps_code": code,
            "observation_date": pd.Timestamp(day).date(),
            "rainfall_mm": rain, "temp_avg_c": temp, "humidity_pct": humidity,
            "weather_condition_code": "GRIDDED_ESTIMATE",
            "source_system": "NASA_POWER",
        })
    return rows


def fetch(regions, days=90):
    end = date.today() - timedelta(days=3)
    start = end - timedelta(days=days - 1)

    def one(region):
        try:
            response = requests.get(URL, params={
                "parameters": "PRECTOTCORR,T2M,RH2M", "community": "AG",
                "longitude": region.longitude, "latitude": region.latitude,
                "start": start.strftime("%Y%m%d"), "end": end.strftime("%Y%m%d"),
                "format": "JSON",
            }, timeout=45)
            response.raise_for_status()
            return parse(response.json(), region.regency_bps_code)
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            log.warning("NASA POWER %s unavailable: %s", region.regency_name, type(exc).__name__)
            return []

    with ThreadPoolExecutor(max_workers=3) as pool:
        batches = pool.map(one, regions.itertuples())
        return pd.DataFrame([row for batch in batches for row in batch])
