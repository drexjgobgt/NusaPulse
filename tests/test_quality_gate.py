import duckdb
import pandas as pd

from config import settings
from src.extractors.pihps import parse as parse_pihps
from src.transformers.entity_resolver import EntityResolver, normalize
from src.transformers.quality_gate import (
    insert_quarantine,
    validate_food_prices,
    validate_weather,
)

RESOLVER = EntityResolver({"Kota Medan": "1271", "Kab. Jember": "3509"})
COMMODITIES = {normalize("Cabai Merah"): 3}


def _row(**overrides):
    row = {
        "location_raw": "Kota Medan",
        "commodity_name": "Cabai Merah",
        "observation_date": "2026-01-01",
        "price_idr": 45000,
        "source_system": "BAPANAS",
    }
    row.update(overrides)
    return row


def test_valid_row_passes_and_resolves_region():
    valid, rejected = validate_food_prices(pd.DataFrame([_row()]), RESOLVER, COMMODITIES)
    assert rejected == []
    assert valid.iloc[0]["regency_bps_code"] == "1271"
    assert valid.iloc[0]["commodity_id"] == 3


def test_price_below_floor_is_quarantined():
    valid, rejected = validate_food_prices(pd.DataFrame([_row(price_idr=0)]), RESOLVER, COMMODITIES)
    assert valid.empty
    assert rejected[0]["error_rule_violated"] == "PRICE_OUT_OF_RANGE"


def test_unknown_region_is_quarantined():
    valid, rejected = validate_food_prices(
        pd.DataFrame([_row(location_raw="Atlantis")]), RESOLVER, COMMODITIES
    )
    assert valid.empty
    assert "UNMAPPED_REGION" in rejected[0]["error_rule_violated"]


def test_fuzzy_alias_resolves():
    assert RESOLVER.resolve("kota  medan") == "1271"


def test_pihps_parse_keeps_only_known_regency_rows():
    payload = {
        "data": [
            {"komoditas": {"nama": "Cabai Merah Besar"},
             "wilayah": {"level": "kabupaten_kota", "nama": "Kota Bandung"},
             "riwayat": [{"tanggal": "2026-11-03", "harga": 30000}]},
            {"komoditas": {"nama": "Cabai Merah Besar"},
             "wilayah": {"level": "provinsi", "nama": "Jawa Barat"},
             "riwayat": [{"tanggal": "2026-11-03", "harga": 32000}]},
            {"komoditas": {"nama": "Tidak Dipakai"},
             "wilayah": {"level": "kabupaten_kota", "nama": "Kota Bandung"},
             "riwayat": [{"tanggal": "2026-11-03", "harga": 1000}]},
        ]
    }
    rows = parse_pihps(payload, {"Cabai Merah Besar": 3}, {"Kota Bandung"})
    assert len(rows) == 1
    assert rows[0]["commodity_id"] == 3
    assert rows[0]["price_idr"] == 30000


def test_quarantine_insert_roundtrip():
    con = duckdb.connect(":memory:")
    con.execute((settings.ROOT / "sql" / "01_init_schema.sql").read_text(encoding="utf-8"))
    count = insert_quarantine(
        con,
        [{"source_system": "BAPANAS", "raw_record": '{"a": 1}',
          "error_rule_violated": "PRICE_OUT_OF_RANGE"}],
    )
    assert count == 1
    assert con.execute(
        "SELECT count(*) FROM silver.quarantine_dead_letter"
    ).fetchone()[0] == 1


def test_weather_range_gate():
    good = pd.DataFrame(
        [{"regency_bps_code": "1271", "observation_date": "2026-01-01",
          "rainfall_mm": 20, "temp_avg_c": 30, "humidity_pct": 80}]
    )
    valid, rejected = validate_weather(good)
    assert len(valid) == 1 and rejected == []

    bad = good.assign(temp_avg_c=99)
    valid, rejected = validate_weather(bad)
    assert valid.empty
    assert rejected[0]["error_rule_violated"] == "TEMPERATURE_OUT_OF_RANGE"
