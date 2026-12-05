"""
build_dashboard.py
Renders the static HTML Data Control & Reconciliation Dashboard into docs/index.html.
Features:
  - Calendar-window scope (2025-01-01 to 2026-12-31) with Period End Date & Report Type
  - Dual interactive filter bars (Company switcher + Metric switcher) driven by config.py
  - Pass Rate calculated honestly as Passed / Total Cases
  - Newest-first sorting with live client-side KPI recalculation
"""

import sys
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd

from finance_app.config import DB_PATH, DOCS_DIR, END_DATE, START_DATE, TARGET_METRICS, TICKERS

BADGE_HTML = {
    "PASS": '<span class="badge badge-pass">PASS</span>',
    "FAIL": '<span class="badge badge-fail">FAIL</span>',
    "OUT_OF_WINDOW": '<span class="badge badge-window">Out of Window</span>',
}

METRIC_DISPLAY_NAMES = {
    "revenue": "Revenue",
    "net_income": "Net Income",
    "total_assets": "Total Assets",
}


def _format_currency(val, break_reason: str) -> str:
    """Formats numeric USD figures or renders a clear availability label for NULL cells."""
    if pd.notna(val):
        return f"${val:,.0f}"
    if break_reason == "VENDOR_WINDOW_ROLLED_OFF":
        return '<span class="muted-label">Out of Window</span>'
    return '<span class="muted-label">Missing</span>'


def build_html_dashboard() -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    if not DB_PATH.exists():
        print("Database not found. Run ingest and reconcile first.")
        return

    conn = sqlite3.connect(DB_PATH)
    summary_df = pd.read_sql("SELECT * FROM v_recon_summary;", conn)
    details_df = pd.read_sql("SELECT * FROM v_recon_details;", conn)
    conn.close()

    total_cases = int(summary_df["total_cases"].iloc[0])
    passed_checks = int(summary_df["passed_checks"].iloc[0])
    failed_checks = int(summary_df["failed_checks"].iloc[0])
    out_of_window_checks = int(summary_df["out_of_window_checks"].iloc[0])
    pass_rate = float(summary_df["pass_rate_pct"].iloc[0] or 0.0)
    last_updated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    # Build Company filter buttons from config.TICKERS
    company_buttons_html = '<button class="filter-btn active" data-ticker="ALL">All Companies</button>\n'
    for ticker in TICKERS:
        company_buttons_html += f'                <button class="filter-btn" data-ticker="{ticker}">{ticker}</button>\n'

    # Build Metric filter buttons from config.TARGET_METRICS
    metric_buttons_html = '<button class="metric-btn active" data-metric="ALL">All Metrics</button>\n'
    for metric in TARGET_METRICS:
        label = METRIC_DISPLAY_NAMES.get(metric, metric.replace("_", " ").title())
        metric_buttons_html += f'                <button class="metric-btn" data-metric="{metric}">{label}</button>\n'

    rows_html = ""
    for _, row in details_df.iterrows():
        status = row["status"]
        reason = row["break_reason"]
        badge = BADGE_HTML.get(status, f'<span class="badge">{status}</span>')
        variance_str = f"{row['variance_pct']:.2f}%" if pd.notna(row["variance_pct"]) else "N/A"

        rows_html += f"""
        <tr data-ticker="{row['ticker']}" data-metric="{row['metric']}" data-status="{status}">
            <td><strong>{row['ticker']}</strong></td>
            <td>{row['metric']}</td>
            <td>{row['period_end_date']}</td>
            <td>{row['report_type']}</td>
            <td>{row['form_type']}</td>
            <td class="num">{_format_currency(row['sec_value'], reason)}</td>
            <td class="num">{_format_currency(row['yfinance_value'], reason)}</td>
            <td class="num">{variance_str}</td>
            <td>{reason}</td>
            <td>{badge}</td>
        </tr>
        """

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Finance App | Research Data Control &amp; Recon Dashboard</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 0; padding: 20px; background-color: #f4f6f9; color: #1e293b; }}
        .container {{ max-width: 1320px; margin: auto; background: white; padding: 30px; border-radius: 8px; box-shadow: 0 4px 12px rgba(0,0,0,0.06); }}
        h1 {{ margin-top: 0; font-size: 24px; }}
        .subtitle {{ color: #64748b; margin-bottom: 20px; font-size: 14px; }}
        .kpi-grid {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 12px; margin-bottom: 24px; }}
        .kpi-card {{ background: #f8fafc; border: 1px solid #e2e8f0; padding: 14px; border-radius: 6px; text-align: center; }}
        .kpi-card h3 {{ margin: 0; font-size: 11px; color: #64748b; text-transform: uppercase; letter-spacing: 0.4px; }}
        .kpi-card p {{ margin: 6px 0 0; font-size: 22px; font-weight: bold; }}
        .kpi-sub {{ display: block; margin-top: 4px; font-size: 11px; color: #94a3b8; }}
        .toolbar {{ display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 14px; margin-bottom: 18px; }}
        .filter-stack {{ display: flex; flex-direction: column; gap: 10px; }}
        .filter-row {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
        .filter-label {{ font-size: 12px; font-weight: 700; color: #64748b; text-transform: uppercase; min-width: 72px; }}
        .filter-btn, .metric-btn {{ background: #f1f5f9; color: #334155; border: 1px solid #cbd5e1; padding: 7px 14px; border-radius: 6px; font-size: 13px; font-weight: 600; cursor: pointer; transition: all 0.15s ease; }}
        .filter-btn:hover, .metric-btn:hover {{ background: #e2e8f0; }}
        .filter-btn.active {{ background: #0f172a; color: #ffffff; border-color: #0f172a; }}
        .metric-btn.active {{ background: #1d4ed8; color: #ffffff; border-color: #1d4ed8; }}
        .download-btn {{ display: inline-block; background: #2563eb; color: white; padding: 9px 16px; border-radius: 6px; text-decoration: none; font-size: 13px; font-weight: 600; }}
        .download-btn:hover {{ background: #1d4ed8; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 8px; }}
        th, td {{ padding: 10px 12px; text-align: left; border-bottom: 1px solid #e2e8f0; font-size: 13px; }}
        th {{ background-color: #f8fafc; color: #475569; font-weight: 600; }}
        td.num, th.num {{ text-align: right; }}
        tr:hover {{ background-color: #f8fafc; }}
        .muted-label {{ color: #64748b; font-style: italic; }}
        .badge {{ padding: 3px 8px; border-radius: 4px; font-weight: 600; font-size: 12px; display: inline-block; }}
        .badge-pass {{ background: #d4edda; color: #155724; }}
        .badge-fail {{ background: #f8d7da; color: #721c24; }}
        .badge-window {{ background: #fff3cd; color: #856404; }}
    </style>
</head>
<body>
    <div class="container">
        <h1>Research Data Control &amp; Recon Dashboard</h1>
        <div class="subtitle">
            Golden Source Reconciliation: SEC EDGAR (10-Q / 10-K) vs. Yahoo Finance &bull; Window: {START_DATE} to {END_DATE} &bull; Tolerance: &plusmn;0.50% &bull; Last Sync: {last_updated}
        </div>

        <div class="kpi-grid">
            <div class="kpi-card">
                <h3>Total Cases</h3>
                <p id="kpi-total">{total_cases}</p>
                <span class="kpi-sub">All Reported Slots</span>
            </div>
            <div class="kpi-card">
                <h3>Passed</h3>
                <p id="kpi-passed" style="color: #16a34a;">{passed_checks}</p>
                <span class="kpi-sub">Exact / &le;0.50% Var</span>
            </div>
            <div class="kpi-card">
                <h3>Failed Breaks</h3>
                <p id="kpi-failed" style="color: #dc2626;">{failed_checks}</p>
                <span class="kpi-sub">Actionable Exceptions</span>
            </div>
            <div class="kpi-card">
                <h3>Out of Window</h3>
                <p id="kpi-window" style="color: #b45309;">{out_of_window_checks}</p>
                <span class="kpi-sub">Rolled Off Vendor 4Q</span>
            </div>
            <div class="kpi-card">
                <h3>Pass Rate</h3>
                <p id="kpi-rate">{pass_rate:.1f}%</p>
                <span class="kpi-sub">Passed / Total Cases</span>
            </div>
        </div>

        <div class="toolbar">
            <div class="filter-stack">
                <div class="filter-row" id="company-filters">
                    <span class="filter-label">Company:</span>
                    {company_buttons_html}
                </div>
                <div class="filter-row" id="metric-filters">
                    <span class="filter-label">Metric:</span>
                    {metric_buttons_html}
                </div>
            </div>
            <a href="daily_exceptions.xlsx" class="download-btn" download>Download Daily Exception Report (.xlsx)</a>
        </div>

        <h2>Reconciliation Detail Matrix (Newest &rarr; Oldest)</h2>
        <table id="recon-table">
            <thead>
                <tr>
                    <th>Ticker</th>
                    <th>Metric</th>
                    <th>Period End Date</th>
                    <th>Report Type</th>
                    <th>SEC Form</th>
                    <th class="num">SEC EDGAR (Golden)</th>
                    <th class="num">yfinance (Vendor)</th>
                    <th class="num">Variance</th>
                    <th>Audit Note</th>
                    <th>Status</th>
                </tr>
            </thead>
            <tbody>
                {rows_html}
            </tbody>
        </table>
    </div>

    <script>
        let activeTicker = 'ALL';
        let activeMetric = 'ALL';

        const companyButtons = document.querySelectorAll('.filter-btn');
        const metricButtons = document.querySelectorAll('.metric-btn');
        const tableRows = document.querySelectorAll('#recon-table tbody tr');

        function applyFilters() {{
            let totalCases = 0;
            let passed = 0;
            let failed = 0;
            let outOfWindow = 0;

            tableRows.forEach(row => {{
                const rowTicker = row.getAttribute('data-ticker');
                const rowMetric = row.getAttribute('data-metric');
                const rowStatus = row.getAttribute('data-status');

                const matchesTicker = (activeTicker === 'ALL' || rowTicker === activeTicker);
                const matchesMetric = (activeMetric === 'ALL' || rowMetric === activeMetric);
                const isVisible = matchesTicker && matchesMetric;

                row.style.display = isVisible ? '' : 'none';

                if (isVisible) {{
                    totalCases++;
                    if (rowStatus === 'PASS') passed++;
                    else if (rowStatus === 'FAIL') failed++;
                    else if (rowStatus === 'OUT_OF_WINDOW') outOfWindow++;
                }}
            }});

            const passRate = totalCases > 0 ? ((passed / totalCases) * 100).toFixed(1) + '%' : 'N/A';

            document.getElementById('kpi-total').textContent = totalCases;
            document.getElementById('kpi-passed').textContent = passed;
            document.getElementById('kpi-failed').textContent = failed;
            document.getElementById('kpi-window').textContent = outOfWindow;
            document.getElementById('kpi-rate').textContent = passRate;
        }}

        companyButtons.forEach(btn => {{
            btn.addEventListener('click', () => {{
                companyButtons.forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                activeTicker = btn.getAttribute('data-ticker');
                applyFilters();
            }});
        }});

        metricButtons.forEach(btn => {{
            btn.addEventListener('click', () => {{
                metricButtons.forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                activeMetric = btn.getAttribute('data-metric');
                applyFilters();
            }});
        }});
    </script>
</body>
</html>
"""

    output_path = DOCS_DIR / "index.html"
    output_path.write_text(html_content, encoding="utf-8")
    print(f"Successfully generated static dashboard at {output_path}")


if __name__ == "__main__":
    build_html_dashboard()