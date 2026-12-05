"""
reconcile.py
Applies deterministic SQL reconciliation views to finance_app.db and prints
an audit summary using Pass Rate = Passed / Total Cases.
"""

import sys
import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from finance_app.config import DB_PATH, SQL_DIR


def run_reconciliation() -> None:
    if not DB_PATH.exists():
        print("Database not found. Run `python -m finance_app.ingest` first.")
        return

    conn = sqlite3.connect(DB_PATH)
    recon_sql = (SQL_DIR / "recon_views.sql").read_text(encoding="utf-8")
    conn.executescript(recon_sql)

    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT
            total_cases,
            passed_checks,
            failed_checks,
            out_of_window_checks,
            pass_rate_pct
        FROM v_recon_summary;
        """
    )
    total, passed, failed, out_of_window, pass_rate = cursor.fetchone()
    pass_rate = pass_rate if pass_rate is not None else 0.0

    print(
        f"Reconciliation Summary -> Total Cases: {total} | Passed: {passed} "
        f"| Failed: {failed} | Out of Window: {out_of_window} "
        f"| Pass Rate (Passed / Total Cases): {pass_rate:.1f}%"
    )

    cursor.execute("SELECT break_reason, COUNT(*) FROM v_recon_details GROUP BY break_reason;")
    for reason, count in cursor.fetchall():
        print(f"  - {reason}: {count}")

    conn.close()


if __name__ == "__main__":
    run_reconciliation()