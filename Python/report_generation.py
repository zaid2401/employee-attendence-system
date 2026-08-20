"""
Employee Attendance Analysis and Performance Monitoring System
----------------------------------------------------------------
Script: report_generation.py

Purpose:
    Builds the polished, HR-ready Excel reports that would actually be
    circulated to management: a monthly attendance report, a department
    summary, an employee performance summary, and a leave report.

Input:
    ../Dataset/cleaned_attendance_data.xlsx
    ../Dataset/employee_summary.xlsx

Output:
    ../Reports/Monthly_Attendance_Report.xlsx
    ../Reports/Department_Summary_Report.xlsx
    ../Reports/Employee_Performance_Summary.xlsx
    ../Reports/Leave_Report.xlsx

Run:
    python report_generation.py
"""

import pandas as pd
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter

CLEAN_PATH = "../Dataset/cleaned_attendance_data.xlsx"
SUMMARY_PATH = "../Dataset/employee_summary.xlsx"
REPORTS_DIR = "../Reports"

HEADER_FILL = PatternFill(start_color="2E5EAA", end_color="2E5EAA", fill_type="solid")
HEADER_FONT = Font(color="FFFFFF", bold=True)


def style_worksheet(writer, sheet_name: str, df: pd.DataFrame):
    """Applies a consistent, presentable HR-report style: bold header,
    frozen top row, and auto-sized columns."""
    ws = writer.sheets[sheet_name]

    for col_idx, col_name in enumerate(df.columns, start=1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center")

        max_len = max(df[col_name].astype(str).map(len).max(), len(str(col_name))) + 3
        ws.column_dimensions[get_column_letter(col_idx)].width = min(max_len, 35)

    ws.freeze_panes = "A2"


def write_report(dataframes: dict, path: str):
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for sheet_name, df in dataframes.items():
            df.to_excel(writer, index=False, sheet_name=sheet_name)
            style_worksheet(writer, sheet_name, df)
    print(f"  saved {path}")


def build_monthly_attendance_report(df: pd.DataFrame, summary_wb_path: str):
    print("Building Monthly Attendance Report...")
    monthly = pd.read_excel(summary_wb_path, sheet_name="Monthly Attendance")
    monthly = monthly.sort_values(["Month", "Department", "Employee Name"])

    monthly_dept = (
        df.groupby(["Month", "Department"], as_index=False)
        .agg(Days_Present=("Is Present", "sum"), Total_Days=("Date", "count"))
    )
    monthly_dept["Attendance %"] = round(
        monthly_dept["Days_Present"] / monthly_dept["Total_Days"] * 100, 2
    )
    monthly_dept = monthly_dept.rename(columns={
        "Days_Present": "Days Present", "Total_Days": "Total Working Days"
    })

    write_report(
        {"Employee-wise Monthly": monthly, "Department-wise Monthly": monthly_dept},
        f"{REPORTS_DIR}/Monthly_Attendance_Report.xlsx",
    )


def build_department_summary_report(df: pd.DataFrame, summary_df: pd.DataFrame):
    print("Building Department Summary Report...")
    dept_summary = df.groupby("Department", as_index=False).agg(
        Headcount=("Employee ID", "nunique"),
        Attendance_Pct=("Is Present", lambda x: round(x.mean() * 100, 2)),
        Avg_Working_Hours=("Working Hours", lambda x: round(x[x > 0].mean(), 2)),
        Total_Overtime_Hours=("Overtime Hours", "sum"),
        Total_Late_Arrivals=("Is Late", "sum"),
        Avg_Performance_Rating=("Performance Rating", "mean"),
    )
    dept_summary["Avg_Performance_Rating"] = dept_summary["Avg_Performance_Rating"].round(2)
    dept_summary["Total_Overtime_Hours"] = dept_summary["Total_Overtime_Hours"].round(1)
    dept_summary = dept_summary.rename(columns={
        "Attendance_Pct": "Attendance %",
        "Avg_Working_Hours": "Average Working Hours",
        "Total_Overtime_Hours": "Total Overtime Hours",
        "Total_Late_Arrivals": "Total Late Arrivals",
        "Avg_Performance_Rating": "Average Performance Rating",
    })
    dept_summary = dept_summary.sort_values("Attendance %", ascending=False)

    avg_salary = summary_df.groupby("Department", as_index=False)["Salary"].mean().round(0)
    avg_salary = avg_salary.rename(columns={"Salary": "Average Salary"})
    dept_summary = dept_summary.merge(avg_salary, on="Department")

    write_report({"Department Summary": dept_summary}, f"{REPORTS_DIR}/Department_Summary_Report.xlsx")


def build_employee_performance_summary(summary_df: pd.DataFrame):
    print("Building Employee Performance Summary...")
    cols = [
        "Employee ID", "Employee Name", "Department", "Designation", "Manager",
        "Attendance Percentage", "Average Working Hours", "Overtime Total",
        "Late Arrival Count", "Total Leaves", "Average Performance Rating", "Salary",
    ]
    perf_summary = summary_df[cols].sort_values("Average Performance Rating", ascending=False)

    top_10 = perf_summary.head(10)
    bottom_10 = perf_summary.tail(10)

    write_report(
        {"Full Performance Summary": perf_summary, "Top 10 Performers": top_10, "Needs Attention (Bottom 10)": bottom_10},
        f"{REPORTS_DIR}/Employee_Performance_Summary.xlsx",
    )


def build_leave_report(df: pd.DataFrame):
    print("Building Leave Report...")
    leave_df = df[df["Attendance Status"] == "Leave"]

    leave_by_employee = leave_df.groupby(
        ["Employee ID", "Employee Name", "Department"], as_index=False
    ).size().rename(columns={"size": "Total Leave Days"}).sort_values("Total Leave Days", ascending=False)

    leave_by_type = leave_df["Leave Type"].value_counts().reset_index()
    leave_by_type.columns = ["Leave Type", "Count"]

    leave_by_dept_month = leave_df.groupby(["Department", "Month"], as_index=False).size().rename(
        columns={"size": "Leave Days"}
    )

    write_report(
        {
            "Leave by Employee": leave_by_employee,
            "Leave by Type": leave_by_type,
            "Leave by Dept & Month": leave_by_dept_month,
        },
        f"{REPORTS_DIR}/Leave_Report.xlsx",
    )


def main():
    print("Loading cleaned data and employee summary...")
    df = pd.read_excel(CLEAN_PATH)
    summary_df = pd.read_excel(SUMMARY_PATH, sheet_name="Employee Summary")

    build_monthly_attendance_report(df, SUMMARY_PATH)
    build_department_summary_report(df, summary_df)
    build_employee_performance_summary(summary_df)
    build_leave_report(df)

    print(f"\nAll reports saved to {REPORTS_DIR}/")


if __name__ == "__main__":
    main()
