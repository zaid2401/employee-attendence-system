"""
Employee Attendance Analysis and Performance Monitoring System
----------------------------------------------------------------
Script: analysis.py

Renders the exploratory data analysis charts to Images/.

A thin wrapper: the chart definitions live in charts.py and every
aggregation comes from the shared app package.

Run:
    python analysis.py
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd

import charts
from app import business, metrics
from app.config import DATASET_DIR, AppConfig, ensure_directories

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
    risk = business.build_risk_register(clean_df, summary, config)

    print("Rendering charts ...")
    written = charts.render_all(clean_df, summary, risk, config)
    for path in written:
        print(f"  {path.name}")

    kpis = metrics.headline_kpis(clean_df)
    print("\n=== EDA SUMMARY ===")
    print(f"Overall attendance : {kpis['attendance_pct']:.2f}%")
    print(f"Absenteeism rate   : {kpis['absenteeism_pct']:.2f}%")
    print(f"Average performance: {kpis['avg_performance']:.2f}")
    print(f"\n{len(written)} charts written.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
