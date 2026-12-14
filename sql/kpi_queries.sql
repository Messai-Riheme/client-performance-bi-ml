-- KPI queries on the star schema. Portable SQL (SQLite, MariaDB, PostgreSQL).
-- Each query starts with a "-- name:" tag; tests/test_bi.py runs every query
-- against SQLite and checks it against the pandas implementation.

-- name: headline_kpis
SELECT
    ROUND(SUM(f.invoice_amount_tnd), 2)                               AS revenue_tnd,
    ROUND(SUM(f.recovered_amount_tnd), 2)                             AS recovered_tnd,
    ROUND(SUM(f.outstanding_amount_tnd), 2)                           AS outstanding_tnd,
    ROUND(SUM(f.recovered_amount_tnd) / SUM(f.invoice_amount_tnd), 4) AS recovery_rate,
    COUNT(*)                                                          AS n_invoices
FROM fact_invoice f;

-- name: kpis_by_segment
SELECT
    s.segment,
    ROUND(SUM(f.invoice_amount_tnd), 2)                               AS revenue_tnd,
    ROUND(SUM(f.recovered_amount_tnd) / SUM(f.invoice_amount_tnd), 4) AS recovery_rate,
    COUNT(*)                                                          AS n_invoices
FROM fact_invoice f
JOIN dim_segment s ON s.segment_key = f.segment_key
GROUP BY s.segment
ORDER BY s.segment;

-- name: revenue_by_year_and_segment
SELECT
    d.year,
    s.segment,
    ROUND(SUM(f.invoice_amount_tnd), 2) AS revenue_tnd
FROM fact_invoice f
JOIN dim_date d    ON d.date_key = f.date_key
JOIN dim_segment s ON s.segment_key = f.segment_key
WHERE f.dq_date_out_of_period = 0
GROUP BY d.year, s.segment
ORDER BY d.year, s.segment;

-- name: top_clients_by_revenue
SELECT
    c.client_name,
    s.segment,
    ROUND(SUM(f.invoice_amount_tnd), 2)                               AS revenue_tnd,
    ROUND(SUM(f.recovered_amount_tnd) / SUM(f.invoice_amount_tnd), 4) AS recovery_rate
FROM fact_invoice f
JOIN dim_client c  ON c.client_key = f.client_key
JOIN dim_segment s ON s.segment_key = f.segment_key
GROUP BY c.client_name, s.segment
ORDER BY revenue_tnd DESC
LIMIT 5;

-- name: recovery_by_department
SELECT
    dep.department,
    ROUND(SUM(f.invoice_amount_tnd), 2)                               AS revenue_tnd,
    ROUND(SUM(f.outstanding_amount_tnd), 2)                           AS outstanding_tnd,
    ROUND(SUM(f.recovered_amount_tnd) / SUM(f.invoice_amount_tnd), 4) AS recovery_rate
FROM fact_invoice f
JOIN dim_department dep ON dep.department_key = f.department_key
GROUP BY dep.department
ORDER BY revenue_tnd DESC;

-- name: data_quality_summary
SELECT
    SUM(dq_balance_mismatch)   AS balance_mismatch,
    SUM(dq_overpaid)           AS overpaid,
    SUM(dq_date_out_of_period) AS date_out_of_period,
    SUM(dq_fx_mismatch)        AS fx_mismatch,
    SUM(dq_vat_mismatch)       AS vat_mismatch,
    SUM(dq_derived_amount)     AS derived_amount
FROM fact_invoice;
