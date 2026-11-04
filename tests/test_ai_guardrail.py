from src.ai_engine.gemini import is_read_only


def test_select_is_allowed():
    assert is_read_only("SELECT * FROM gold.fact_commodity_weather_mart")
    assert is_read_only("WITH x AS (SELECT 1) SELECT * FROM x")


def test_writes_and_stacked_statements_are_rejected():
    assert not is_read_only("DELETE FROM gold.fact_anomaly_events")
    assert not is_read_only("SELECT 1; DROP TABLE gold.fact_anomaly_events")
    assert not is_read_only("CREATE TABLE x (a INT)")
    assert not is_read_only("PRAGMA database_list")
