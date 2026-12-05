# Automated Financial Data Reconciliation Pipeline

An event-driven, production-grade financial data reconciliation and auditing pipeline comparing official regulatory filings (**SEC EDGAR**) against market vendor data (**Yahoo Finance**) across major technology and semiconductor companies (`NVDA`, `GOOGL`, `AAPL`, `TXN`, `QCOM`).

Live Dashboard: [https://toni-leung.github.io/finance-app/](https://toni-leung.github.io/finance-app/)

---

## Architecture & Tech Stack

* **Language & Core Libraries:** Python 3.12 (`yfinance`, `edgartools`, `pandas`, `openpyxl`, `python-dotenv`)
* **Database & SQL Engine:** SQLite (`data/finance_app.db`) with deterministic SQL views (`sql/recon_views.sql`) enforcing rigorous business logic.
* **Reporting & Delivery:** 
  * Static HTML/JS Dashboard with dual interactive company/metric filtering and live KPI recalculation (`docs/index.html`)
  * Color-coded Excel Exception Report (`docs/daily_exceptions.xlsx`)
* **Hosting & CI/CD:** GitHub Pages with automated static site deployment.

---

## Key Engineering Features

1. **Golden Source vs. Vendor Reconciliation:**
   * Treats SEC EDGAR (Form 10-Q and Form 10-K XBRL feeds) as the golden regulatory source of truth.
   * Cross-references against Yahoo Finance vendor statements within a strict calendar window (`2025-01-01` to `2026-12-31`).
2. **Institutional Data-Quality Safeguards:**
   * **Exact XBRL Concept Mapping:** Ignores loose text matching; enforces official US-GAAP tags (e.g., `us-gaap_Revenues`, `us-gaap_Assets`) and filters out segment/dimensional breakdowns (`dimension == False`).
   * **3-Month Standalone Isolation:** Automatically resolves 10-Q cumulative year-to-date income statements to isolate true standalone quarterly performance.
   * **Fiscal Calendar Asymmetry & Vendor Windows:** Gracefully handles 52-week fiscal calendar snapping (e.g., January year-ends like NVIDIA) and categorizes historical vendor retention limits (`OUT_OF_WINDOW`) separately from genuine data exceptions (`FAIL`).
3. **Honest Pass Rate Metrics:**
   * Calculates Pass Rate strictly as $\text{Passed} / \text{Total Cases}$ across all expected reporting slots to ensure transparent, uninflated coverage auditing.

---

## Project Structure

```text
finance-app/
├── .github/workflows/       # GitHub Pages deployment workflow
├── data/                    # Local SQLite staging database (git-ignored)
├── docs/                    # Published GitHub Pages site & Excel report
│   ├── index.html           # Interactive HTML Dashboard
│   └── daily_exceptions.xlsx# Formatted Excel Exception Report
├── finance_app/             # Python application package
│   ├── __init__.py
│   ├── build_dashboard.py   # Renders static HTML control dashboard
│   ├── config.py            # Centralized pipeline configuration & rules
│   ├── export_excel.py      # Generates styled Excel audit workbook
│   ├── ingest.py            # Multi-source extraction (SEC EDGAR + yfinance)
│   └── reconcile.py         # Executes SQL recon views and prints summary
├── sql/                     # Deterministic SQL scripts
│   ├── recon_views.sql      # Reconciliation matching & KPI rollup views
│   └── schema.sql           # Staging table blueprints
├── requirements.txt         # Direct project dependencies
└── README.md
