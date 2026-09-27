"""
Employee Attendance Analysis and Performance Monitoring System
----------------------------------------------------------------
Script: business_metrics.py

Calculates the Bradford Factor, cost impact and employee risk register,
then writes the business impact report.

A thin wrapper: the model lives in app/business.py, shared with the
dashboard's Business Impact page. Every assumption comes from config.json,
which is editable on the dashboard's Settings page.

Run:
    python business_metrics.py
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd

from app import business, metrics, reporting
from app.config import (DATASET_DIR, REPORTS_DIR, AppConfig,
                        configure_console, ensure_directories)

CLEAN_PATH = DATASET_DIR / "cleaned_attendance_data.xlsx"
OUTPUT_PATH = REPORTS_DIR / "Business_Impact_Analysis.xlsx"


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
    risk = business.build_risk_register(clean_df, summary, config)
    months = business.period_months(clean_df)
    symbol = config.currency_symbol

    print("=" * 70)
    print("BUSINESS IMPACT AND COST ANALYSIS")
    print("=" * 70)
    print(f"Period covered: {months:.1f} months")

    if risk["Salary"].notna().any():
        absence = risk["Cost of Absenteeism"].sum()
        overtime = risk["Overtime Cost"].sum()
        total = risk["Total Cost Impact"].sum()
        print(f"\nCost of absenteeism : {symbol}{absence:,.0f}  "
              f"({absence / total * 100:.1f}%)")
        print(f"Overtime cost       : {symbol}{overtime:,.0f}  "
              f"({overtime / total * 100:.1f}%)")
        print(f"TOTAL impact        : {symbol}{total:,.0f}")
        print(f"Annualised          : {symbol}{risk['Annualised Cost Impact'].sum():,.0f}")
    else:
        print("\nNo Salary column - financial analysis unavailable.")

    print(f"\nHigh-risk employees   : "
          f"{int((risk['Risk Category'] == 'High').sum())} of {len(risk)}")
    print(f"Above Bradford trigger: "
          f"{int((risk['Bradford Factor'] >= config.bradford_serious).sum())} of {len(risk)}")
    print("\nBradford bands:")
    print(risk["Bradford Band"].value_counts().to_string())

    print("\nINTERVENTION BUSINESS CASE")
    print(business.intervention_business_case(risk, config, months).to_string(index=False))

    OUTPUT_PATH.write_bytes(reporting.business_impact_report(clean_df, summary, config))
    print(f"\nReport saved to: {OUTPUT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
