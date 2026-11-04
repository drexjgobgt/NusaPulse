-- NusaPulse warehouse: silver (3NF) + gold (star schema marts).
-- DuckDB dialect. Postgres needs only minor type swaps (JSONB, SERIAL).

CREATE SCHEMA IF NOT EXISTS silver;
CREATE SCHEMA IF NOT EXISTS gold;

CREATE TABLE IF NOT EXISTS silver.weather_source_observations (
    regency_bps_code VARCHAR NOT NULL,
    observation_date DATE NOT NULL,
    source_system VARCHAR NOT NULL,
    rainfall_mm DOUBLE,
    temp_avg_c DOUBLE,
    humidity_pct DOUBLE,
    weather_condition_code VARCHAR,
    PRIMARY KEY (regency_bps_code, observation_date, source_system)
);

CREATE TABLE IF NOT EXISTS silver.ref_provinces (
    province_bps_code VARCHAR PRIMARY KEY,
    province_name     VARCHAR NOT NULL,
    iso_code          VARCHAR
);

CREATE TABLE IF NOT EXISTS silver.ref_regencies (
    regency_bps_code  VARCHAR PRIMARY KEY,
    province_bps_code VARCHAR NOT NULL,
    regency_name      VARCHAR NOT NULL,
    latitude          DOUBLE,
    longitude         DOUBLE,
    is_production_hub BOOLEAN DEFAULT FALSE,
    bmkg_adm4_code    VARCHAR,
    price_multiplier  DOUBLE DEFAULT 1.0
);

CREATE TABLE IF NOT EXISTS silver.ref_commodities (
    commodity_id   INTEGER PRIMARY KEY,
    commodity_name VARCHAR NOT NULL,
    category       VARCHAR,
    standard_unit  VARCHAR,
    base_price     DOUBLE
);

CREATE TABLE IF NOT EXISTS silver.entity_mapping_aliases (
    source_system            VARCHAR NOT NULL,
    raw_location_string      VARCHAR NOT NULL,
    mapped_regency_bps_code  VARCHAR NOT NULL,
    PRIMARY KEY (source_system, raw_location_string)
);

CREATE TABLE IF NOT EXISTS silver.silver_food_prices (
    regency_bps_code VARCHAR NOT NULL,
    commodity_id     INTEGER NOT NULL,
    observation_date DATE NOT NULL,
    price_idr        DECIMAL(12,2) NOT NULL,
    is_interpolated  BOOLEAN DEFAULT FALSE,
    source_system    VARCHAR,
    source_unit      VARCHAR,
    ingested_at      TIMESTAMP DEFAULT current_timestamp,
    PRIMARY KEY (regency_bps_code, commodity_id, observation_date)
);

-- Existing warehouses predate source_unit; keep the unit a source reported.
ALTER TABLE silver.silver_food_prices ADD COLUMN IF NOT EXISTS source_unit VARCHAR;

CREATE TABLE IF NOT EXISTS silver.silver_weather_daily (
    regency_bps_code       VARCHAR NOT NULL,
    observation_date       DATE NOT NULL,
    rainfall_mm            DECIMAL(6,2),
    temp_avg_c             DECIMAL(4,2),
    humidity_pct           DECIMAL(5,2),
    weather_condition_code VARCHAR,
    source_system          VARCHAR,
    ingested_at            TIMESTAMP DEFAULT current_timestamp,
    PRIMARY KEY (regency_bps_code, observation_date)
);

CREATE TABLE IF NOT EXISTS silver.quarantine_dead_letter (
    source_system       VARCHAR,
    failed_at           TIMESTAMP DEFAULT current_timestamp,
    raw_record          JSON,
    error_rule_violated VARCHAR
);

-- Per-run record of which sources were attempted and what they returned.
-- Observation dates alone cannot show "attempted but empty".
CREATE TABLE IF NOT EXISTS silver.ingest_run (
    run_at        TIMESTAMP,
    domain        VARCHAR,
    source_system VARCHAR,
    rows_fetched  INTEGER,
    rows_valid    INTEGER,
    latest_date   DATE,
    status        VARCHAR,
    PRIMARY KEY (run_at, domain, source_system)
);

CREATE TABLE IF NOT EXISTS gold.fact_commodity_weather_mart (
    observation_date  DATE,
    regency_bps_code  VARCHAR,
    commodity_id      INTEGER,
    price_idr         DECIMAL(12,2),
    dod_pct           DOUBLE,
    wow_pct           DOUBLE,
    rainfall_mm       DOUBLE,
    rainfall_7d       DOUBLE,
    rainfall_14d      DOUBLE,
    z_score           DOUBLE,
    is_anomaly        BOOLEAN,
    anomaly_direction VARCHAR
);

CREATE TABLE IF NOT EXISTS gold.fact_anomaly_events (
    event_id              VARCHAR PRIMARY KEY,
    observation_date      DATE,
    regency_bps_code      VARCHAR,
    commodity_id          INTEGER,
    z_score               DOUBLE,
    wow_pct               DOUBLE,
    root_cause_category   VARCHAR,
    confidence_score      DOUBLE,
    summary_explanation_id TEXT,
    recommended_action    TEXT,
    news_links            JSON,
    ai_provider           VARCHAR,
    created_at            TIMESTAMP DEFAULT current_timestamp
);

CREATE OR REPLACE VIEW gold.dim_region AS
SELECT r.regency_bps_code,
       r.regency_name,
       p.province_bps_code,
       p.province_name,
       r.latitude,
       r.longitude,
       r.is_production_hub
FROM silver.ref_regencies r
JOIN silver.ref_provinces p USING (province_bps_code);

CREATE OR REPLACE VIEW gold.dim_date AS
SELECT d::DATE                       AS date_key,
       dayofweek(d)                  AS day_of_week,
       weekofyear(d)                 AS week_of_year,
       month(d)                      AS month,
       year(d)                       AS year,
       (dayofweek(d) IN (0, 6))      AS is_weekend
FROM range(DATE '2024-01-01', DATE '2027-12-31', INTERVAL 1 DAY) t(d);
