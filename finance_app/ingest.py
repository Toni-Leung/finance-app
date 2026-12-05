"""
ingest.py
Extracts financial metrics with Period End Dates between 2025-01-01 and 2026-12-31
from Yahoo Finance (vendor) and SEC EDGAR (golden source) into SQLite staging tables.

Report Type mapping:
  - 'Quarterly Report' -> SEC Form 10-Q (3M standalone) vs. yfinance Quarterly
  - 'Annual Report'    -> SEC Form 10-K (12M annual)    vs. yfinance Annual
"""

import os
import re
import sys
import time
import sqlite3
from pathlib import Path
from typing import Iterable

# Ensure project root is on sys.path so this script runs cleanly whether invoked as:
#   `python -m finance_app.ingest`  OR  `python .\finance_app\ingest.py`
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd
import yfinance as yf
from dotenv import load_dotenv
from edgar import Company, set_identity

from finance_app.config import (
    DATE_ALIGNMENT_DAYS,
    DB_PATH,
    END_DATE,
    REPORT_TYPE_ANNUAL,
    REPORT_TYPE_QUARTERLY,
    SEC_XBRL_CONCEPTS,
    SQL_DIR,
    START_DATE,
    TICKERS,
    YFINANCE_LABELS,
)

# SEC EDGAR requires a valid User-Agent string ("Name email@domain.com") on every API request
load_dotenv(PROJECT_ROOT / ".env")
set_identity(os.getenv("EDGAR_IDENTITY", "Toni Leung toni.leung@example.com"))


def init_db(conn: sqlite3.Connection) -> None:
    """Recreates clean staging tables from sql/schema.sql."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    schema_sql = (SQL_DIR / "schema.sql").read_text(encoding="utf-8")
    conn.executescript(schema_sql)


def _is_in_date_window(period_end: str) -> bool:
    """Returns True if period_end ('YYYY-MM-DD') falls within [START_DATE, END_DATE]."""
    return START_DATE <= period_end <= END_DATE


def _is_near_any_date(target_date: str, reference_dates: Iterable[pd.Timestamp], days: int) -> bool:
    """
    Returns True if target_date is within +/- `days` of any date in reference_dates.
    Used on BOTH feeds to prevent duplicate fiscal year-end rows:
      - In yfinance: skips the 3M Q4 column that shares a date with the Annual Report.
      - In SEC 10-Q: skips the comparative prior year-end Balance Sheet column.
    """
    target_ts = pd.to_datetime(target_date)
    return any(abs((target_ts - ref_ts).days) <= days for ref_ts in reference_dates)


def _extract_yf_metric(df: pd.DataFrame, candidate_labels: list[str], col) -> float | None:
    """Safely looks up an exact row label in a yfinance DataFrame for a given date column."""
    if df is None or df.empty or col not in df.columns:
        return None
    for label in candidate_labels:
        if label in df.index:
            val = df.loc[label, col]
            if pd.notna(val):
                return float(val)
    return None


def _store_yf_statement(
    cursor: sqlite3.Cursor,
    ticker: str,
    inc_df: pd.DataFrame,
    bs_df: pd.DataFrame,
    report_type: str,
    annual_dates: set[pd.Timestamp] | None = None,
) -> int:
    """Writes either Quarterly Report or Annual Report rows from yfinance into stg_yfinance."""
    if inc_df is None or inc_df.empty:
        return 0

    inserted = 0
    for col in inc_df.columns:
        period_end = pd.to_datetime(col).strftime("%Y-%m-%d")
        if not _is_in_date_window(period_end):
            continue

        # Skip yfinance's 3M Q4 column when it coincides with the company's Annual Report date
        if report_type == REPORT_TYPE_QUARTERLY and annual_dates:
            if _is_near_any_date(period_end, annual_dates, DATE_ALIGNMENT_DAYS):
                continue

        metrics_map = {
            "revenue": _extract_yf_metric(inc_df, YFINANCE_LABELS["revenue"], col),
            "net_income": _extract_yf_metric(inc_df, YFINANCE_LABELS["net_income"], col),
            "total_assets": _extract_yf_metric(bs_df, YFINANCE_LABELS["total_assets"], col),
        }

        for metric_name, val in metrics_map.items():
            if val is not None:
                cursor.execute(
                    """
                    INSERT OR REPLACE INTO stg_yfinance
                        (ticker, metric, report_type, period_end_date, value)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (ticker, metric_name, report_type, period_end, val),
                )
                inserted += 1
    return inserted


def ingest_yfinance_data(conn: sqlite3.Connection) -> list[str]:
    """Pulls Annual Report and Quarterly Report figures from Yahoo Finance."""
    print(f"Ingesting Yahoo Finance data ({START_DATE} to {END_DATE})...")
    cursor = conn.cursor()
    failed_tickers: list[str] = []

    for ticker in TICKERS:
        try:
            stock = yf.Ticker(ticker)
            ann_inc = stock.income_stmt
            ann_bs = stock.balance_sheet
            q_inc = stock.quarterly_income_stmt
            q_bs = stock.quarterly_balance_sheet

            # Collect unique Annual Report dates first so Q4 quarterly columns can be skipped cleanly
            annual_dates: set[pd.Timestamp] = (
                {pd.to_datetime(c) for c in ann_inc.columns}
                if ann_inc is not None and not ann_inc.empty
                else set()
            )

            ann_count = _store_yf_statement(
                cursor, ticker, ann_inc, ann_bs, REPORT_TYPE_ANNUAL
            )
            q_count = _store_yf_statement(
                cursor, ticker, q_inc, q_bs, REPORT_TYPE_QUARTERLY, annual_dates=annual_dates
            )

            conn.commit()
            print(f"[{ticker}] yfinance complete ({q_count} quarterly, {ann_count} annual points).")
        except Exception as exc:
            failed_tickers.append(ticker)
            print(f"[{ticker}] Error ingesting yfinance: {exc}")

    return failed_tickers


def _parse_sec_dataframe(df: pd.DataFrame, target_metrics: list[str], is_flow_metric: bool) -> dict:
    """
    Parses an edgartools financial statement DataFrame into {(metric, period_end_date): value}.
    - Filters out segment/dimensional rows (`dimension == False`).
    - Matches exact US-GAAP XBRL concept names.
    - For 10-Q flow metrics, keeps the smallest magnitude per date to isolate 3-month
      standalone quarterly figures from 6M/9M year-to-date cumulative columns.
    """
    extracted: dict[tuple[str, str], float] = {}
    if df is None or df.empty:
        return extracted

    if "dimension" in df.columns:
        df = df[df["dimension"] == False]  # noqa: E712

    date_cols = [c for c in df.columns if re.search(r"\d{4}-\d{2}-\d{2}", str(c))]

    for metric in target_metrics:
        allowed_concepts = SEC_XBRL_CONCEPTS[metric]
        if "concept" in df.columns:
            matched_rows = df[df["concept"].isin(allowed_concepts)]
        else:
            matched_rows = df[df.index.isin(allowed_concepts)]

        if matched_rows.empty:
            continue

        row = matched_rows.iloc[0]
        for col in date_cols:
            date_match = re.search(r"(\d{4}-\d{2}-\d{2})", str(col))
            if not date_match:
                continue
            period_end = date_match.group(1)

            raw_val = row.get(col)
            if pd.isna(raw_val):
                continue

            try:
                val = float(raw_val)
            except (TypeError, ValueError):
                continue

            # Ignore per-share / ratio rows (< $1M) if an XBRL tag ever collides
            if abs(val) < 1_000_000:
                continue

            key = (metric, period_end)
            if key not in extracted:
                extracted[key] = val
            elif is_flow_metric and abs(val) < abs(extracted[key]):
                extracted[key] = val

    return extracted


def _extract_filing_records(filing_obj) -> dict:
    """Extracts income statement and balance sheet records from a single edgartools filing."""
    fin = getattr(filing_obj, "financials", None)
    if fin is None:
        return {}

    inc_stmt = fin.income_statement() if hasattr(fin, "income_statement") else None
    bs_stmt = fin.balance_sheet() if hasattr(fin, "balance_sheet") else None

    inc_df = inc_stmt.to_dataframe() if inc_stmt is not None else pd.DataFrame()
    bs_df = bs_stmt.to_dataframe() if bs_stmt is not None else pd.DataFrame()

    records = {}
    records.update(_parse_sec_dataframe(inc_df, ["revenue", "net_income"], is_flow_metric=True))
    records.update(_parse_sec_dataframe(bs_df, ["total_assets"], is_flow_metric=False))
    return records


def _fetch_filing_with_retry(filing, retries: int = 3, delay_sec: float = 2.0) -> dict:
    """Downloads a single SEC filing with exponential backoff for transient HTTP 504/503 errors."""
    for attempt in range(1, retries + 1):
        try:
            return _extract_filing_records(filing.obj())
        except Exception as exc:
            if attempt == retries:
                raise
            wait_time = delay_sec * attempt
            print(f"    Retry {attempt}/{retries - 1} in {wait_time:.0f}s after SEC error ({exc})...")
            time.sleep(wait_time)
    return {}


def ingest_sec_data(conn: sqlite3.Connection) -> list[str]:
    """
    Pulls official SEC EDGAR filings for periods between START_DATE and END_DATE:
      1. Form 10-K -> 'Annual Report' (processed FIRST to capture fiscal year-end dates)
      2. Form 10-Q -> 'Quarterly Report' (skips prior year-end comparative balance sheet columns)
    """
    print(f"Ingesting SEC EDGAR data ({START_DATE} to {END_DATE})...")
    cursor = conn.cursor()
    failed_tickers: list[str] = []

    for ticker in TICKERS:
        try:
            company = Company(ticker)
            q_inserted = 0
            ann_inserted = 0
            annual_dates: set[pd.Timestamp] = set()

            # 1. Fetch Form 10-K filings FIRST so we know every Annual Report period-end date
            filings_10k = company.get_filings(form="10-K").latest(2)
            for filing in filings_10k:
                records = _fetch_filing_with_retry(filing)
                for (metric, period_end), val in records.items():
                    if not _is_in_date_window(period_end):
                        continue
                    annual_dates.add(pd.to_datetime(period_end))
                    cursor.execute(
                        """
                        INSERT OR IGNORE INTO stg_sec_edgar
                            (ticker, metric, report_type, form_type, period_end_date, value)
                        VALUES (?, ?, ?, '10-K', ?, ?)
                        """,
                        (ticker, metric, REPORT_TYPE_ANNUAL, period_end, val),
                    )
                    ann_inserted += cursor.rowcount

            # 2. Fetch Form 10-Q filings, skipping any comparative column that lands on an
            #    Annual Report date (e.g., 10-Q Balance Sheet showing prior year-end Total Assets)
            filings_10q = company.get_filings(form="10-Q").latest(8)
            for filing in filings_10q:
                if str(getattr(filing, "filing_date", "")) < START_DATE:
                    continue
                records = _fetch_filing_with_retry(filing)
                for (metric, period_end), val in records.items():
                    if not _is_in_date_window(period_end):
                        continue
                    if annual_dates and _is_near_any_date(period_end, annual_dates, DATE_ALIGNMENT_DAYS):
                        continue
                    cursor.execute(
                        """
                        INSERT OR IGNORE INTO stg_sec_edgar
                            (ticker, metric, report_type, form_type, period_end_date, value)
                        VALUES (?, ?, ?, '10-Q', ?, ?)
                        """,
                        (ticker, metric, REPORT_TYPE_QUARTERLY, period_end, val),
                    )
                    q_inserted += cursor.rowcount

            conn.commit()
            print(f"[{ticker}] SEC EDGAR complete ({q_inserted} 10-Q points, {ann_inserted} 10-K points).")
        except Exception as exc:
            failed_tickers.append(ticker)
            print(f"[{ticker}] Error ingesting SEC data: {exc}")

    return failed_tickers


if __name__ == "__main__":
    connection = sqlite3.connect(DB_PATH)
    init_db(connection)
    yf_failures = ingest_yfinance_data(connection)
    sec_failures = ingest_sec_data(connection)
    connection.close()

    # Fail loudly if any ticker errored out so CI/CD (GitHub Actions) never masks a broken run
    if yf_failures or sec_failures:
        raise RuntimeError(f"Ingestion failed for yfinance={yf_failures}, sec={sec_failures}")
    print("All data ingestion tasks completed successfully.")