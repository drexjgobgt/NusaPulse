from unittest.mock import patch

import pandas as pd

from src.extractors import bmkg, openmeteo, pihps


class _Response:
    status_code = 200

    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def test_bmkg_malformed_region_is_skipped_not_raised():
    regions = pd.DataFrame([{
        "regency_bps_code": "1271", "regency_name": "Kota Medan",
        "bmkg_adm4_code": "12.71.01.1001",
    }])
    payload = {"data": [{"cuaca": [[{"datetime": "2026-12-18T07:00:00Z", "t": 28, "hu": 80}]]}]}
    with patch.object(bmkg.requests, "get", return_value=_Response(payload)):
        frame = bmkg.fetch(regions)
    assert frame.empty


def test_openmeteo_missing_daily_field_is_skipped_not_raised():
    regions = pd.DataFrame([{
        "regency_bps_code": "1271", "regency_name": "Kota Medan",
        "latitude": 3.59, "longitude": 98.67,
    }])
    payload = {"daily": {"time": ["2026-12-18"], "temperature_2m_mean": [28.0]}}
    with patch.object(openmeteo._session, "get", return_value=_Response(payload)):
        frame = openmeteo.fetch(regions)
    assert frame.empty


def test_pihps_non_object_payload_is_skipped_not_raised():
    with patch.object(pihps._session, "get", return_value=_Response(["bukan objek"])):
        rows = pihps._fetch_one("Sumatera Utara", "Beras Kualitas Medium I", 90, 1, {"Kota Medan"})
    assert rows == []
