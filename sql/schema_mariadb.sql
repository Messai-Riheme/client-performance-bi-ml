-- =====================================================================
-- Data warehouse: client financial performance (star schema, Kimball)
-- Target: MariaDB 10.4+ / MySQL 8 (also runs on SQLite with minor edits)
-- Grain of the fact table: one invoice (LOCAL or EXPORT).
-- =====================================================================

CREATE TABLE IF NOT EXISTS dim_date (
    date_key     INT          PRIMARY KEY,          -- yyyymmdd
    date         DATE         NOT NULL,
    day          TINYINT      NOT NULL,
    month        TINYINT      NOT NULL,
    month_name   VARCHAR(12)  NOT NULL,
    quarter      TINYINT      NOT NULL,
    year         SMALLINT     NOT NULL,
    year_month   CHAR(7)      NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_segment (
    segment_key    TINYINT     PRIMARY KEY,
    segment        VARCHAR(10) NOT NULL UNIQUE,     -- LOCAL | EXPORT
    segment_label  VARCHAR(40) NOT NULL,
    currency       CHAR(3)     NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_client (
    client_key   INT          PRIMARY KEY,
    client_name  VARCHAR(120) NOT NULL UNIQUE,
    country      VARCHAR(60),
    segment      VARCHAR(10)
);

CREATE TABLE IF NOT EXISTS dim_country (
    country_key  INT          PRIMARY KEY,
    country      VARCHAR(60)  NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dim_department (
    department_key INT         PRIMARY KEY,
    department     VARCHAR(60) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dim_bank (
    bank_key     INT          PRIMARY KEY,
    bank         VARCHAR(60)  NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS fact_invoice (
    invoice_key            INT           PRIMARY KEY,
    invoice_id             INT           NOT NULL,
    date_key               INT,
    client_key             INT           NOT NULL,
    country_key            INT,
    department_key         INT,
    bank_key               INT,
    segment_key            TINYINT       NOT NULL,
    currency               CHAR(3)       NOT NULL,
    fx_rate_tnd            DECIMAL(10,4) NOT NULL,
    invoice_amount         DECIMAL(14,2),
    recovered_amount       DECIMAL(14,2),
    outstanding_amount     DECIMAL(14,2),
    invoice_amount_tnd     DECIMAL(14,2),
    recovered_amount_tnd   DECIMAL(14,2),
    outstanding_amount_tnd DECIMAL(14,2),
    -- data-quality flags produced by the cleaning step
    dq_derived_amount      BOOLEAN NOT NULL DEFAULT FALSE,
    dq_balance_mismatch    BOOLEAN NOT NULL DEFAULT FALSE,
    dq_overpaid            BOOLEAN NOT NULL DEFAULT FALSE,
    dq_negative_amount     BOOLEAN NOT NULL DEFAULT FALSE,
    dq_missing_amount      BOOLEAN NOT NULL DEFAULT FALSE,
    dq_date_out_of_period  BOOLEAN NOT NULL DEFAULT FALSE,
    dq_missing_date        BOOLEAN NOT NULL DEFAULT FALSE,
    dq_fx_mismatch         BOOLEAN NOT NULL DEFAULT FALSE,
    dq_vat_mismatch        BOOLEAN NOT NULL DEFAULT FALSE,
    UNIQUE (segment_key, invoice_id),
    FOREIGN KEY (date_key)       REFERENCES dim_date (date_key),
    FOREIGN KEY (client_key)     REFERENCES dim_client (client_key),
    FOREIGN KEY (country_key)    REFERENCES dim_country (country_key),
    FOREIGN KEY (department_key) REFERENCES dim_department (department_key),
    FOREIGN KEY (bank_key)       REFERENCES dim_bank (bank_key),
    FOREIGN KEY (segment_key)    REFERENCES dim_segment (segment_key)
);

CREATE INDEX idx_fact_date    ON fact_invoice (date_key);
CREATE INDEX idx_fact_client  ON fact_invoice (client_key);
CREATE INDEX idx_fact_segment ON fact_invoice (segment_key);
