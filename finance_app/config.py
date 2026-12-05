"""
config.py
Centralized configuration for the Finance App reconciliation pipeline.
Keeping constants in one module eliminates 'magic numbers' and duplicated lists
across ingestion, reconciliation, and reporting scripts.
"""

from pathlib import Path

# Resolve project root dynamically so scripts run reliably from any working directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "finance_app.db"
SQL_DIR = PROJECT_ROOT / "sql"
DOCS_DIR = PROJECT_ROOT / "docs"

# Target US domestic tickers (adding a new ticker requires zero fiscal-calendar configuration)
TICKERS = ["NVDA", "GOOGL", "AAPL", "TXN", "QCOM"]

# Target financial metrics to reconcile
TARGET_METRICS = ["revenue", "net_income", "total_assets"]

# Pure calendar date window applied to Period End Date ('YYYY-MM-DD')
START_DATE = "2025-01-01"
END_DATE = "2026-12-31"

# Deterministic tolerance rules for SQL reconciliation
VARIANCE_TOLERANCE_PCT = 0.5   # Flag break if |vendor - sec| / |sec| > 0.50%
DATE_ALIGNMENT_DAYS = 10       # Allow +/- 10 days for 52-week fiscal calendar alignment

# Standardized report type labels shared across Python, SQL, Excel, and HTML
REPORT_TYPE_QUARTERLY = "Quarterly Report"
REPORT_TYPE_ANNUAL = "Annual Report"

# Exact US-GAAP XBRL tags used by SEC EDGAR.
# Matching exact tags prevents 'Cost of revenue' or segment lines from overwriting totals.
SEC_XBRL_CONCEPTS = {
    "revenue": {
        "us-gaap_Revenues",
        "us-gaap_RevenueFromContractWithCustomerExcludingAssessedTax",
        "us-gaap_SalesRevenueNet",
    },
    "net_income": {
        "us-gaap_NetIncomeLoss",
        "us-gaap_ProfitLoss",
    },
    "total_assets": {
        "us-gaap_Assets",
    },
}

# Exact row labels in Yahoo Finance DataFrames (never match loose substrings)
YFINANCE_LABELS = {
    "revenue": ["Total Revenue", "Operating Revenue"],
    "net_income": ["Net Income", "Net Income Common Stockholders"],
    "total_assets": ["Total Assets"],
}