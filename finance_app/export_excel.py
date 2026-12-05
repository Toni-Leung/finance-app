"""
export_excel.py
Generates a formatted, color-coded Excel Exception Report (docs/daily_exceptions.xlsx)
sorted newest-first by Period End Date.
"""

import sys
import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from finance_app.config import DB_PATH, DOCS_DIR

STATUS_STYLES = {
    "PASS": ("PASS", PatternFill(start_color="D4EDDA", end_color="D4EDDA", fill_type="solid")),
    "FAIL": ("FAIL", PatternFill(start_color="F8D7DA", end_color="F8D7DA", fill_type="solid")),
    "OUT_OF_WINDOW": ("Out of Window", PatternFill(start_color="FFF3CD", end_color="FFF3CD", fill_type="solid")),
}


def _format_cell_value(val, break_reason: str):
    """Formats numeric values or displays a clear availability note for NULL cells."""
    if pd.notna(val):
        return float(val)
    if break_reason == "VENDOR_WINDOW_ROLLED_OFF":
        return "Out of Window"
    return "Missing"


def export_to_excel() -> None:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    excel_path = DOCS_DIR / "daily_exceptions.xlsx"

    if not DB_PATH.exists():
        print("Database not found. Run ingest and reconcile first.")
        return

    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql("SELECT * FROM v_recon_details;", conn)
    conn.close()

    wb = Workbook()
    ws = wb.active
    ws.title = "Exception Report"
    ws.views.sheetView[0].showGridLines = True

    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")

    headers = [
        "Ticker",
        "Metric",
        "Period End Date",
        "Report Type",
        "SEC Form",
        "SEC EDGAR (Golden)",
        "yfinance (Vendor)",
        "Variance (%)",
        "Audit Note",
        "Status",
    ]
    ws.append(headers)

    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for _, row in df.iterrows():
        status_code = row["status"]
        reason = row["break_reason"]
        status_label, fill = STATUS_STYLES.get(
            status_code,
            (status_code, PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")),
        )

        sec_val = _format_cell_value(row["sec_value"], reason)
        yf_val = _format_cell_value(row["yfinance_value"], reason)
        var_val = f"{row['variance_pct']:.2f}%" if pd.notna(row["variance_pct"]) else "N/A"

        ws.append([
            row["ticker"],
            row["metric"],
            row["period_end_date"],
            row["report_type"],
            row["form_type"],
            sec_val,
            yf_val,
            var_val,
            reason,
            status_label,
        ])

        row_idx = ws.max_row
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=row_idx, column=col_idx)
            cell.fill = fill
            if col_idx in (6, 7) and isinstance(cell.value, (int, float)):
                cell.number_format = "#,##0"
                cell.alignment = Alignment(horizontal="right")
            else:
                cell.alignment = Alignment(horizontal="center")

    for col in ws.columns:
        max_len = max(len(str(cell.value or "")) for cell in col)
        ws.column_dimensions[col[0].column_letter].width = max_len + 4

    wb.save(excel_path)
    print(f"Successfully generated Excel exception report at {excel_path}")


if __name__ == "__main__":
    export_to_excel()