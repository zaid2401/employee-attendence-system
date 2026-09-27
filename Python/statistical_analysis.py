"""
Employee Attendance Analysis and Performance Monitoring System
----------------------------------------------------------------
Script: statistical_analysis.py

Runs the five hypothesis tests and writes the statistical report.

A thin wrapper: the tests live in app/statistics.py, shared with the
dashboard's Statistical Analysis page.

Run:
    python statistical_analysis.py
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd

from app import metrics, reporting, statistics
from app.config import (DATASET_DIR, REPORTS_DIR, AppConfig,
                        configure_console, ensure_directories)

CLEAN_PATH = DATASET_DIR / "cleaned_attendance_data.xlsx"
OUTPUT_PATH = REPORTS_DIR / "Statistical_Analysis_Report.xlsx"


def main() -> int:
    configure_console()
    ensure_directories()

    if not CLEAN_PATH.exists():
        print(f"ERROR: {CLEAN_PATH} not found. Run data_cleaning.py first.")
        return 1

    config = AppConfig.load()
    clean_df = pd.read_excel(CLEAN_PATH)
    clean_df["Date"] = pd.to_datetime(clean_df["Date"])
    summary = metrics.employee_summary(clean_df)

    print("=" * 70)
    print(f"INFERENTIAL STATISTICAL ANALYSIS  (alpha = {config.alpha})")
    print("=" * 70)

    print("\nDESCRIPTIVE STATISTICS")
    print(statistics.descriptive_statistics(summary).to_string(index=False))

    print("\nNORMALITY (Shapiro-Wilk)")
    print(statistics.normality_tests(summary, config).to_string(index=False))

    print("\nHYPOTHESIS TESTS")
    for result in statistics.run_all_tests(clean_df, summary, config):
        print(f"\n{result.key}: {result.hypothesis}")
        print(f"  H0: {result.null_hypothesis}")
        if result.skipped:
            print(f"  NOT TESTED - {result.skip_reason}")
            continue
        print(f"  {result.test_name}: statistic = {result.statistic:.4f}, "
              f"df = {result.dof}, p = {result.p_value:.4f}")
        print(f"  {result.effect_size}")
        print(f"  {result.decision}")
        if result.interpretation:
            print(f"  {result.interpretation}")

    print("\nCORRELATION MATRIX")
    print(statistics.correlation_matrix(summary).to_string())

    OUTPUT_PATH.write_bytes(reporting.statistical_report(clean_df, summary, config))
    print(f"\nReport saved to: {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
