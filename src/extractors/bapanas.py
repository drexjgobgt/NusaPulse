"""Bapanas PIHPS client (secondary source).

shortcut: endpoint currently returns 401 / site in maintenance; returns an empty
frame and lets the pipeline use PIHPS or seed. Re-enable when Bapanas publishes a
stable public endpoint or API key.
"""
from __future__ import annotations

import logging

import pandas as pd
import requests

from config import settings

log = logging.getLogger(__name__)


def fetch(observation_date=None) -> pd.DataFrame:
    params = {"tanggal": str(observation_date or pd.Timestamp.today().date())}
    try:
        response = requests.get(
            settings.BAPANAS_URL,
            params=params,
            headers={"Accept": "application/json"},
            timeout=20,
        )
        if response.status_code != 200:
            log.warning("Bapanas unavailable (HTTP %s); using fallback", response.status_code)
            return pd.DataFrame()
        payload = response.json()
    except (requests.RequestException, ValueError) as exc:
        log.warning("Bapanas fetch failed: %s", exc)
        return pd.DataFrame()

    records = payload.get("data", payload) if isinstance(payload, dict) else payload
    rows = []
    for record in records if isinstance(records, list) else []:
        rows.append(
            {
                "location_raw": record.get("provinsi") or record.get("kabupaten"),
                "commodity_name": record.get("komoditas") or record.get("nama_komoditas"),
                "observation_date": record.get("tanggal") or params["tanggal"],
                "price_idr": record.get("harga") or record.get("harga_eceran"),
                "source_system": "BAPANAS",
            }
        )
    return pd.DataFrame(rows)
