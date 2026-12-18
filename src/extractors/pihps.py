"""PIHPS food prices via the free harga-pangan.fly.dev aggregator.

Unofficial mirror of Bank Indonesia PIHPS: 90 days of retail prices per
kabupaten/kota, no auth. Falls back to seed when unreachable.
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from config import settings

log = logging.getLogger(__name__)
BASE = "https://harga-pangan.fly.dev"
MAX_WORKERS = 4

# 168 requests per run (21 commodities x 8 provinces) trip the mirror's rate limit.
_session = requests.Session()
_session.mount(
    "https://",
    HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1.5,
                                  status_forcelist=[429, 500, 502, 503, 504],
                                  respect_retry_after_header=True)),
)


def parse(payload: dict, commodity_ids: dict[str, int], targets: set[str]) -> list[dict]:
    rows = []
    for block in payload.get("data", []):
        commodity = block.get("komoditas", {})
        commodity_id = commodity_ids.get(commodity.get("nama", ""))
        region = block.get("wilayah", {})
        if commodity_id is None or region.get("level") != "kabupaten_kota":
            continue
        if region.get("nama") not in targets:
            continue
        for point in block.get("riwayat", []):
            rows.append(
                {
                    "location_raw": region["nama"],
                    "commodity_id": commodity_id,
                    "observation_date": point.get("tanggal"),
                    "price_idr": point.get("harga"),
                    # Kept so a unit disagreement with our catalog is visible, not silent.
                    "source_unit": commodity.get("satuan"),
                    "source_system": "PIHPS",
                }
            )
    return rows


def _fetch_one(province: str, commodity: str, days: int, commodity_id: int, targets: set[str]):
    try:
        response = _session.get(
            f"{BASE}/harga/historis",
            params={"komoditas": commodity, "provinsi": province, "hari": days},
            timeout=30,
        )
        response.raise_for_status()
        return parse(response.json(), {commodity: commodity_id}, targets)
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as exc:
        log.warning("PIHPS %s/%s failed: %s", province, commodity, exc)
        return []


def fetch(regions: pd.DataFrame, days: int = 90) -> pd.DataFrame:
    commodities = pd.read_csv(settings.ROOT / "config" / "commodities_seed.csv")
    names = dict(zip(commodities["commodity_name"], commodities["commodity_id"]))
    targets = set(regions["regency_name"])
    provinces = sorted(regions["province_name"].dropna().unique())

    rows: list[dict] = []
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = [
            pool.submit(_fetch_one, province, name, days, int(cid), targets)
            for province in provinces
            for name, cid in names.items()
        ]
        for future in as_completed(futures):
            rows.extend(future.result())

    if not rows:
        log.warning("PIHPS returned no rows; pipeline will fall back")
        return pd.DataFrame()
    return pd.DataFrame(rows).drop_duplicates(
        ["location_raw", "commodity_id", "observation_date"]
    )
