"""
Employee Attendance Analysis and Performance Monitoring System
----------------------------------------------------------------
Script: run_pipeline.py

Batch entry point. Runs the whole analysis end to end and writes every
output to disk -- the command-line equivalent of uploading a file through
the dashboard.

All calculations come from the `app` package, which is the same code the
web application uses. There is no second implementation to drift.

Usage:
    python run_pipeline.py                        # process the bundled sample
    python run_pipeline.py --input my_export.xlsx # process a real export
    python run_pipeline.py --input data.csv --save-db --name "Q1 FY26"

Options:
    --input PATH    Attendance file to process. Defaults to the sample dataset.
    --save-db       Also store the cleaned data in data/attendance.db so the
                    dashboard picks it up.
    --name TEXT     Dataset name used with --save-db.
    --no-charts     Skip chart rendering (faster).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import cleaning, database, metrics, reporting, statistics, validation  # noqa: E402
from app import business                                                        # noqa: E402
from app.config import (DATASET_DIR, REPORTS_DIR, AppConfig,                    # noqa: E402
                        configure_console, ensure_directories)

DEFAULT_INPUT = DATASET_DIR / "raw_attendance_data.xlsx"


def banner(text: str) -> None:
    print("\n" + "=" * 70)
    print(text)
    print("=" * 70)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the HR attendance analysis pipeline.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT,
                        help="Attendance file to process.")
    parser.add_argument("--save-db", action="store_true",
                        help="Store the cleaned dataset for the dashboard.")
    parser.add_argument("--name", type=str, default="",
                        help="Dataset name used with --save-db.")
    parser.add_argument("--no-charts", action="store_true", help="Skip chart rendering.")
    args = parser.parse_args()

    configure_console()
    ensure_directories()
    config = AppConfig.load()

    if not args.input.exists():
        print(f"ERROR: input file not found: {args.input}")
        print("Run data_generation.py first to create the sample dataset, "
              "or pass --input with a real export.")
        return 1

    # --- 1. Validate -------------------------------------------------
    banner(f"1. VALIDATING  {args.input.name}")
    raw, report = validation.validate_file(args.input, args.input.name)
    print(report.summary_line())
    for issue in report.issues:
        rows = f"  [{issue.affected_rows:,} rows]" if issue.affected_rows else ""
        print(f"  {issue.severity.upper():<8} {issue.message}{rows}")

    if not report.is_valid:
        print("\nAborting: the file has errors that must be fixed first.")
        return 1

    # --- 2. Clean ----------------------------------------------------
    banner("2. CLEANING")
    clean_df, clean_report = cleaning.clean(raw)
    print(clean_report.to_frame().to_string(index=False))

    if clean_df.empty:
        print("\nAborting: no usable rows survived cleaning.")
        return 1

    summary = metrics.employee_summary(clean_df)

    # --- 3. Headline figures ----------------------------------------
    banner("3. HEADLINE FIGURES")
    kpis = metrics.headline_kpis(clean_df)
    print(f"  Employees              : {kpis['total_employees']:,}")
    print(f"  Records                : {len(clean_df):,}")
    print(f"  Attendance rate        : {kpis['attendance_pct']:.2f}%")
    print(f"  Absenteeism rate       : {kpis['absenteeism_pct']:.2f}%")
    print(f"  Average working hours  : {kpis['avg_working_hours']:.2f}")
    print(f"  Average performance    : {kpis['avg_performance']:.2f}")

    # --- 4. Hypothesis testing --------------------------------------
    banner(f"4. HYPOTHESIS TESTING  (alpha = {config.alpha})")
    for result in statistics.run_all_tests(clean_df, summary, config):
        if result.skipped:
            print(f"  {result.key}: not tested - {result.skip_reason}")
        else:
            print(f"  {result.key}: p = {result.p_value:.4f} | {result.effect_size} "
                  f"| {result.decision}")

    # --- 5. Business impact -----------------------------------------
    banner("5. BUSINESS IMPACT")
    risk = business.build_risk_register(clean_df, summary, config)
    symbol = config.currency_symbol

    if risk["Salary"].notna().any():
        absence = risk["Cost of Absenteeism"].sum()
        overtime = risk["Overtime Cost"].sum()
        total = risk["Total Cost Impact"].sum()
        share = overtime / total * 100 if total else 0
        print(f"  Cost of absenteeism    : {symbol}{absence:,.0f}")
        print(f"  Overtime cost          : {symbol}{overtime:,.0f}  ({share:.1f}% of total)")
        print(f"  Total impact           : {symbol}{total:,.0f}")
        print(f"  Annualised             : {symbol}{risk['Annualised Cost Impact'].sum():,.0f}")
    else:
        print("  No Salary column - financial analysis unavailable.")

    print(f"  High-risk employees    : {int((risk['Risk Category'] == 'High').sum())} "
          f"of {len(risk)}")
    print(f"  Above Bradford trigger : "
          f"{int((risk['Bradford Factor'] >= config.bradford_serious).sum())} of {len(risk)}")

    # --- 6. Charts ---------------------------------------------------
    if not args.no_charts:
        banner("6. CHARTS")
        try:
            import charts                              # local module, optional
            written = charts.render_all(clean_df, summary, risk, config)
            print(f"  {len(written)} charts written to Images/")
        except ImportError:
            print("  charts.py not found - skipping chart rendering.")

    # --- 7. Reports --------------------------------------------------
    banner("7. REPORTS")
    written = reporting.save_all(clean_df, summary, config, REPORTS_DIR)
    for path in written:
        print(f"  {path.name}  ({path.stat().st_size / 1024:,.0f} KB)")

    # --- 8. Persist --------------------------------------------------
    if args.save_db:
        banner("8. SAVING TO DATABASE")
        name = args.name or args.input.stem
        dataset_id = database.save_dataset(
            clean_df, name=name, source_filename=args.input.name,
            notes="Created by run_pipeline.py",
        )
        print(f"  Stored as dataset #{dataset_id} ('{name}').")
        print("  The dashboard will pick this up automatically.")

    banner("PIPELINE COMPLETE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
