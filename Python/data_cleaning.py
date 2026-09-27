"""
Employee Attendance Analysis and Performance Monitoring System
----------------------------------------------------------------
Script: data_cleaning.py

Cleans the raw attendance export and writes the cleaned dataset plus the
employee and monthly summaries.

This is a thin command-line wrapper. The cleaning logic lives in
app/cleaning.py, which is the same code the dashboard uses, so there is no
second implementation to drift out of sync.

Run:
    python data_cleaning.py
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd

from app import cleaning, metrics, validation
from app.config import DATASET_DIR, ensure_directories

RAW_PATH = DATASET_DIR / "raw_attendance_data.xlsx"
CLEAN_PATH = DATASET_DIR / "cleaned_attendance_data.xlsx"
SUMMARY_PATH = DATASET_DIR / "employee_summary.xlsx"


def main() -> int:
    ensure_directories()

    if not RAW_PATH.exists():
        print(f"ERROR: {RAW_PATH} not found. Run data_generation.py first.")
        return 1

    print(f"Loading {RAW_PATH.name} ...")
    raw, report = validation.validate_file(RAW_PATH, RAW_PATH.name)
    print(report.summary_line())

    if not report.is_valid:
        for issue in report.errors:
            print(f"  ERROR: {issue.message}")
        return 1

    clean_df, clean_report = cleaning.clean(raw)
    print(clean_report.to_frame().to_string(index=False))

    clean_df.to_excel(CLEAN_PATH, index=False, sheet_name="Cleaned Attendance")

    with pd.ExcelWriter(SUMMARY_PATH, engine="openpyxl") as writer:
        metrics.employee_summary(clean_df).to_excel(
            writer, index=False, sheet_name="Employee Summary")
        metrics.monthly_summary(clean_df).to_excel(
            writer, index=False, sheet_name="Monthly Attendance")

    print(f"\nCleaned dataset : {CLEAN_PATH}")
    print(f"Employee summary: {SUMMARY_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
