"""
Formatted Excel report generation.

Reports are written to an in-memory buffer rather than straight to disk,
so the same function serves a command-line script that saves a file and a
web download button that streams bytes to the browser.

Every workbook carries an Assumptions sheet. A cost figure without its
assumptions is not auditable, and an HR manager circulating these numbers
to a finance committee needs to be able to answer "where did that come
from?".
"""

from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import business, metrics, statistics
from .config import AppConfig

HEADER_FILL = PatternFill(start_color="1F3B63", end_color="1F3B63", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True)
MAX_COLUMN_WIDTH = 38


def _style_sheet(writer: pd.ExcelWriter, sheet_name: str, df: pd.DataFrame) -> None:
    """Bold header band, frozen top row, sensible column widths."""
    worksheet = writer.sheets[sheet_name]

    for index, column_name in enumerate(df.columns, start=1):
        cell = worksheet.cell(row=1, column=index)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center")

        try:
            widest_value = df[column_name].astype(str).map(len).max()
        except (ValueError, TypeError):
            widest_value = 0
        width = max(int(widest_value or 0), len(str(column_name))) + 3
        worksheet.column_dimensions[get_column_letter(index)].width = min(width, MAX_COLUMN_WIDTH)

    worksheet.freeze_panes = "A2"


def _assumptions_frame(config: AppConfig) -> pd.DataFrame:
    return pd.DataFrame(config.assumptions_table(), columns=["Assumption", "Value"])


def write_workbook(sheets: dict[str, pd.DataFrame], config: AppConfig | None = None) -> bytes:
    """Builds a styled multi-sheet workbook and returns it as bytes."""
    buffer = io.BytesIO()

    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for sheet_name, frame in sheets.items():
            if frame is None or frame.empty:
                frame = pd.DataFrame({"Note": ["No data available for this section."]})
            # Excel sheet names are capped at 31 characters
            safe_name = sheet_name[:31]
            frame.to_excel(writer, index=False, sheet_name=safe_name)
            _style_sheet(writer, safe_name, frame)

        if config is not None:
            assumptions = _assumptions_frame(config)
            assumptions.to_excel(writer, index=False, sheet_name="Assumptions")
            _style_sheet(writer, "Assumptions", assumptions)

    return buffer.getvalue()


# ----------------------------------------------------------------------
# Individual reports
# ----------------------------------------------------------------------

def monthly_attendance_report(clean_df: pd.DataFrame, config: AppConfig) -> bytes:
    monthly = metrics.monthly_summary(clean_df)

    by_department = clean_df.groupby(["Month", "Department"], as_index=False).agg(
        Days_Present=("Is Present", "sum"),
        Days_Absent=("Is Absent", "sum"),
        Total_Days=("Date", "count"),
    )
    by_department["Attendance %"] = (
        by_department["Days_Present"] / by_department["Total_Days"] * 100
    ).round(2)
    by_department = by_department.rename(columns={
        "Days_Present": "Days Present",
        "Days_Absent": "Days Absent",
        "Total_Days": "Total Working Days",
    })

    return write_workbook({
        "Employee-wise Monthly": monthly.sort_values(["Month", "Employee Name"]),
        "Department-wise Monthly": by_department,
    }, config)


def department_summary_report(clean_df: pd.DataFrame, summary: pd.DataFrame,
                              config: AppConfig) -> bytes:
    department = metrics.department_summary(clean_df)

    average_salary = (summary.groupby("Department", as_index=False)["Salary"]
                      .mean().round(0).rename(columns={"Salary": "Average Salary"}))
    department = department.merge(average_salary, on="Department", how="left")

    return write_workbook({"Department Summary": department}, config)


def performance_summary_report(summary: pd.DataFrame, config: AppConfig) -> bytes:
    columns = [c for c in [
        "Employee ID", "Employee Name", "Department", "Designation", "Manager",
        "Attendance Percentage", "Average Working Hours", "Overtime Total",
        "Late Arrival Count", "Total Leaves", "Average Performance Rating", "Salary",
    ] if c in summary.columns]

    ranked = summary[columns].sort_values("Average Performance Rating", ascending=False)

    return write_workbook({
        "Full Performance Summary": ranked,
        "Top 10 Performers": ranked.head(10),
        "Needs Attention": ranked.tail(10),
    }, config)


def leave_report(clean_df: pd.DataFrame, config: AppConfig) -> bytes:
    leave = clean_df[clean_df["Attendance Status"] == "Leave"]

    if leave.empty:
        return write_workbook({"Leave Report": pd.DataFrame()}, config)

    by_employee = (leave.groupby(["Employee ID", "Employee Name", "Department"],
                                as_index=False)
                   .size().rename(columns={"size": "Total Leave Days"})
                   .sort_values("Total Leave Days", ascending=False))

    by_type = metrics.leave_breakdown(clean_df)

    by_department_month = (leave.groupby(["Department", "Month"], as_index=False)
                           .size().rename(columns={"size": "Leave Days"}))

    return write_workbook({
        "Leave by Employee": by_employee,
        "Leave by Type": by_type,
        "Leave by Dept and Month": by_department_month,
    }, config)


def statistical_report(clean_df: pd.DataFrame, summary: pd.DataFrame,
                       config: AppConfig) -> bytes:
    results = statistics.run_all_tests(clean_df, summary, config)

    # Key Findings leads the workbook deliberately. A reader opening a
    # statistical report wants the conclusions and what follows from them;
    # the tests that produced them belong behind that, not in front of it.
    findings = statistics.key_findings(clean_df, summary, config)
    findings_frame = pd.DataFrame([
        {
            "Finding": f.headline,
            "Measure": f.metric,
            "What it means": f.meaning,
            "Recommended action": f.action,
            "Statistical basis": f.basis,
        }
        for f in findings
    ])

    sheets: dict[str, pd.DataFrame] = {
        "Key Findings": findings_frame,
        "Notable Relationships": statistics.notable_correlations(summary),
        "Hypothesis Summary": statistics.results_frame(results),
        "Descriptive Statistics": statistics.descriptive_statistics(summary),
        "Normality Tests": statistics.normality_tests(summary, config),
        "Correlation Matrix": statistics.correlation_matrix(summary).reset_index().rename(
            columns={"index": "Variable"}
        ),
        "Interpretation": pd.DataFrame([
            {"Hypothesis": r.hypothesis,
             "Decision": r.skip_reason if r.skipped else r.decision,
             "Interpretation": r.interpretation}
            for r in results
        ]),
    }

    for result in results:
        if "tukey" in result.detail:
            sheets[f"{result.key} Tukey Post-Hoc"] = result.detail["tukey"]

    return write_workbook(sheets, config)


def business_impact_report(clean_df: pd.DataFrame, summary: pd.DataFrame,
                           config: AppConfig) -> bytes:
    risk = business.build_risk_register(clean_df, summary, config)
    months = business.period_months(clean_df)

    register = business.register_view(risk)
    watchlist = register[register["Risk Category"] == "High"] if "Risk Category" in register else pd.DataFrame()

    bradford = business.bradford_factor(clean_df, config).sort_values(
        "Bradford Factor", ascending=False
    )

    return write_workbook({
        "Executive Business Case": business.intervention_business_case(risk, config, months),
        "Department Cost Summary": business.department_cost_summary(risk),
        "Employee Risk Register": register,
        "HR Watchlist": watchlist,
        "Bradford Factor Detail": bradford,
    }, config)


# ----------------------------------------------------------------------
# Bundle
# ----------------------------------------------------------------------

REPORT_BUILDERS = {
    "Monthly_Attendance_Report.xlsx": "monthly attendance, employee and department level",
    "Department_Summary_Report.xlsx": "department KPIs including salary",
    "Employee_Performance_Summary.xlsx": "performance ranking with top and bottom 10",
    "Leave_Report.xlsx": "leave by employee, type, department and month",
    "Statistical_Analysis_Report.xlsx": "hypothesis tests, descriptives and correlations",
    "Business_Impact_Analysis.xlsx": "Bradford, costing, risk register and watchlist",
}


def build_all(clean_df: pd.DataFrame, summary: pd.DataFrame,
              config: AppConfig) -> dict[str, bytes]:
    """Generates every report, keyed by filename."""
    return {
        "Monthly_Attendance_Report.xlsx": monthly_attendance_report(clean_df, config),
        "Department_Summary_Report.xlsx": department_summary_report(clean_df, summary, config),
        "Employee_Performance_Summary.xlsx": performance_summary_report(summary, config),
        "Leave_Report.xlsx": leave_report(clean_df, config),
        "Statistical_Analysis_Report.xlsx": statistical_report(clean_df, summary, config),
        "Business_Impact_Analysis.xlsx": business_impact_report(clean_df, summary, config),
    }


def save_all(clean_df: pd.DataFrame, summary: pd.DataFrame, config: AppConfig,
             output_dir: Path) -> list[Path]:
    """Writes every report to disk. Used by the command-line pipeline."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    written = []
    for filename, payload in build_all(clean_df, summary, config).items():
        destination = output_dir / filename
        destination.write_bytes(payload)
        written.append(destination)
    return written


def bundle_zip(reports: dict[str, bytes]) -> bytes:
    """Packs the reports into a single zip for one-click download."""
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for filename, payload in reports.items():
            archive.writestr(filename, payload)
    return buffer.getvalue()
