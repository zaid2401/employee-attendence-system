"""
Employee Attendance Analysis and Performance Monitoring System
----------------------------------------------------------------
Script: report_generation.py

Writes every formatted Excel report to Reports/.

A thin wrapper: the workbook builders live in app/reporting.py, shared
with the dashboard's Reports page.

Run:
    python report_generation.py
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd

from app import metrics, reporting
from app.config import DATASET_DIR, REPORTS_DIR, AppConfig, ensure_directories

CLEAN_PATH = DATASET_DIR / "cleaned_attendance_data.xlsx"


def main() -> int:
    ensure_directories()

    if not CLEAN_PATH.exists():
        print(f"ERROR: {CLEAN_PATH} not found. Run data_cleaning.py first.")
        return 1

    config = AppConfig.load()
    clean_df = pd.read_excel(CLEAN_PATH)
    clean_df["Date"] = pd.to_datetime(clean_df["Date"])
    summary = metrics.employee_summary(clean_df)

    print("Building reports ...")
    for path in reporting.save_all(clean_df, summary, config, REPORTS_DIR):
        print(f"  {path.name}  ({path.stat().st_size / 1024:,.0f} KB)")

    print(f"\nAll reports saved to {REPORTS_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
