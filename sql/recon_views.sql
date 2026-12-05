-- sql/recon_views.sql
-- Deterministic SQL Reconciliation Engine.
-- Matches SEC EDGAR (Golden Source) against Yahoo Finance (Vendor) by Ticker, Metric,
-- Report Type ('Annual Report' / 'Quarterly Report'), and +/-10-day Period End Date.

DROP VIEW IF EXISTS v_recon_summary;
DROP VIEW IF EXISTS v_recon_details;

CREATE VIEW v_recon_details AS
WITH matched_records AS (
    -- 1. Left join SEC Golden Source to Yahoo Finance using a +/- 10-day date window
    --    to accommodate 52-week fiscal calendars cleanly.
    SELECT
        s.ticker AS ticker,
        s.metric AS metric,
        s.period_end_date AS period_end_date,
        s.report_type AS report_type,
        s.form_type AS form_type,
        s.value AS sec_value,
        y.value AS yfinance_value
    FROM stg_sec_edgar s
    LEFT JOIN stg_yfinance y
        ON s.ticker = y.ticker
        AND s.metric = y.metric
        AND s.report_type = y.report_type
        AND ABS(julianday(s.period_end_date) - julianday(y.period_end_date)) <= 10

    UNION ALL

    -- 2. Anti-join to capture any Yahoo Finance record missing from SEC staging
    --    (portable across all SQLite versions without relying on FULL OUTER JOIN).
    SELECT
        y.ticker AS ticker,
        y.metric AS metric,
        y.period_end_date AS period_end_date,
        y.report_type AS report_type,
        CASE WHEN y.report_type = 'Annual Report' THEN '10-K' ELSE '10-Q' END AS form_type,
        NULL AS sec_value,
        y.value AS yfinance_value
    FROM stg_yfinance y
    LEFT JOIN stg_sec_edgar s
        ON s.ticker = y.ticker
        AND s.metric = y.metric
        AND s.report_type = y.report_type
        AND ABS(julianday(s.period_end_date) - julianday(y.period_end_date)) <= 10
    WHERE s.ticker IS NULL
)
SELECT
    ticker,
    metric,
    period_end_date,
    report_type,
    form_type,
    sec_value,
    yfinance_value,
    -- Percentage variance is computed only when both sources exist and SEC is non-zero
    CASE
        WHEN sec_value IS NULL OR yfinance_value IS NULL OR sec_value = 0 THEN NULL
        ELSE ROUND(ABS(yfinance_value - sec_value) / ABS(sec_value) * 100.0, 4)
    END AS variance_pct,
    -- Root-cause audit classification
    CASE
        WHEN sec_value IS NULL AND yfinance_value IS NOT NULL THEN 'MISSING_IN_SEC'
        WHEN sec_value IS NOT NULL AND yfinance_value IS NULL THEN 'VENDOR_WINDOW_ROLLED_OFF'
        WHEN ABS(yfinance_value - sec_value) / ABS(sec_value) > 0.005 THEN 'VALUE_VARIANCE'
        ELSE 'MATCH'
    END AS break_reason,
    -- 3-state control gate:
    --   PASS          -> Both feeds present and within +/-0.50% tolerance
    --   OUT_OF_WINDOW -> Exists in SEC EDGAR, rolled off yfinance's 4Q/5Q retention limit
    --   FAIL          -> True exception (value mismatch > 0.50% or missing in SEC golden source)
    CASE
        WHEN sec_value IS NOT NULL AND yfinance_value IS NULL THEN 'OUT_OF_WINDOW'
        WHEN sec_value IS NOT NULL
         AND yfinance_value IS NOT NULL
         AND ABS(yfinance_value - sec_value) / ABS(sec_value) <= 0.005 THEN 'PASS'
        ELSE 'FAIL'
    END AS status
FROM matched_records
-- Sort newest Period End Date first
ORDER BY period_end_date DESC, ticker ASC, metric ASC;

-- Executive KPI rollup view: Pass Rate = Passed / Total Cases
CREATE VIEW v_recon_summary AS
SELECT
    COUNT(*) AS total_cases,
    COALESCE(SUM(CASE WHEN status = 'PASS' THEN 1 ELSE 0 END), 0) AS passed_checks,
    COALESCE(SUM(CASE WHEN status = 'FAIL' THEN 1 ELSE 0 END), 0) AS failed_checks,
    COALESCE(SUM(CASE WHEN status = 'OUT_OF_WINDOW' THEN 1 ELSE 0 END), 0) AS out_of_window_checks,
    ROUND(
        COALESCE(SUM(CASE WHEN status = 'PASS' THEN 1.0 ELSE 0.0 END), 0.0) / NULLIF(COUNT(*), 0) * 100.0,
        1
    ) AS pass_rate_pct
FROM v_recon_details;