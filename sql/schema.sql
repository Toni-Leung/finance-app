-- sql/schema.sql
-- Database blueprint: defines strictly numeric staging tables for both data feeds.
-- Dropping staging tables before creation guarantees schema updates apply cleanly
-- on every full refresh without manually deleting finance_app.db.

DROP TABLE IF EXISTS dim_periods;
DROP TABLE IF EXISTS stg_yfinance;
DROP TABLE IF EXISTS stg_sec_edgar;

CREATE TABLE stg_yfinance (
    ticker TEXT NOT NULL,
    metric TEXT NOT NULL,              -- 'revenue', 'net_income', 'total_assets'
    report_type TEXT NOT NULL,         -- 'Quarterly Report' or 'Annual Report'
    period_end_date TEXT NOT NULL,     -- ISO date 'YYYY-MM-DD'
    value REAL NOT NULL,               -- Strictly numeric USD figure
    ingested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (ticker, metric, report_type, period_end_date)
);

CREATE TABLE stg_sec_edgar (
    ticker TEXT NOT NULL,
    metric TEXT NOT NULL,              -- 'revenue', 'net_income', 'total_assets'
    report_type TEXT NOT NULL,         -- 'Quarterly Report' (10-Q) or 'Annual Report' (10-K)
    form_type TEXT NOT NULL,           -- '10-Q' or '10-K'
    period_end_date TEXT NOT NULL,     -- Exact SEC period-end date 'YYYY-MM-DD'
    value REAL NOT NULL,               -- Strictly numeric USD figure
    ingested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (ticker, metric, report_type, period_end_date)
);