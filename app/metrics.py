"""
Aggregation from daily records to the units managers actually work with.

Two grains matter:

    employee_summary()  one row per employee   -- the unit for individual action
    monthly_summary()   one row per employee-month -- the unit for trend analysis

The employee grain is also the statistically correct unit for ANOVA,
correlation and t-tests. Repeated daily observations of the same person
are not independent, so testing at row level would be pseudo-replication
and would inflate significance.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def _mean_of_worked_hours(series: pd.Series) -> float:
    """Average hours across days actually worked, ignoring zero-hour days.

    Including absent days would drag the average down and misrepresent how
    long people work when they are present.
    """
    worked = series[series > 0]
    return round(worked.mean(), 2) if len(worked) else 0.0


def employee_summary(df: pd.DataFrame) -> pd.DataFrame:
    """One row per employee with the aggregated attendance KPIs."""
    grouped = df.groupby(
        ["Employee ID", "Employee Name", "Department", "Designation", "Manager"],
        as_index=False,
    ).agg(
        Total_Days=("Date", "count"),
        Days_Present=("Is Present", "sum"),
        Days_Absent=("Is Absent", "sum"),
        Total_Leaves=("Is Leave", "sum"),
        Late_Arrival_Count=("Is Late", "sum"),
        Average_Working_Hours=("Working Hours", _mean_of_worked_hours),
        Overtime_Total=("Overtime Hours", "sum"),
        Average_Performance_Rating=("Performance Rating", "mean"),
        Salary=("Salary", "first"),
    )

    grouped["Attendance Percentage"] = (
        grouped["Days_Present"] / grouped["Total_Days"] * 100
    ).round(2)
    grouped["Absenteeism Rate %"] = (
        grouped["Days_Absent"] / grouped["Total_Days"] * 100
    ).round(2)
    grouped["Average_Performance_Rating"] = grouped["Average_Performance_Rating"].round(2)
    grouped["Overtime_Total"] = grouped["Overtime_Total"].round(1)

    grouped = grouped.rename(columns={
        "Total_Days": "Total Working Days",
        "Days_Present": "Days Present",
        "Days_Absent": "Days Absent",
        "Total_Leaves": "Total Leaves",
        "Late_Arrival_Count": "Late Arrival Count",
        "Average_Working_Hours": "Average Working Hours",
        "Overtime_Total": "Overtime Total",
        "Average_Performance_Rating": "Average Performance Rating",
    })

    return (grouped
            .sort_values("Attendance Percentage", ascending=False)
            .reset_index(drop=True))


def monthly_summary(df: pd.DataFrame) -> pd.DataFrame:
    """One row per employee per month, for trend analysis and monthly reports."""
    monthly = df.groupby(
        ["Employee ID", "Employee Name", "Department", "Month", "Month Name"],
        as_index=False,
    ).agg(
        Days_Present=("Is Present", "sum"),
        Days_Absent=("Is Absent", "sum"),
        Total_Leaves=("Is Leave", "sum"),
        Total_Days=("Date", "count"),
        Average_Working_Hours=("Working Hours", _mean_of_worked_hours),
    )

    monthly["Monthly Attendance %"] = (
        monthly["Days_Present"] / monthly["Total_Days"] * 100
    ).round(2)

    return monthly.rename(columns={
        "Days_Present": "Days Present",
        "Days_Absent": "Days Absent",
        "Total_Leaves": "Total Leaves",
        "Total_Days": "Total Working Days",
        "Average_Working_Hours": "Average Working Hours",
    })


def department_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Department-level roll-up."""
    dept = df.groupby("Department", as_index=False).agg(
        Headcount=("Employee ID", "nunique"),
        Attendance_Pct=("Is Present", lambda x: round(x.mean() * 100, 2)),
        Absenteeism_Pct=("Is Absent", lambda x: round(x.mean() * 100, 2)),
        Avg_Working_Hours=("Working Hours", _mean_of_worked_hours),
        Total_Overtime_Hours=("Overtime Hours", "sum"),
        Total_Late_Arrivals=("Is Late", "sum"),
        Avg_Performance_Rating=("Performance Rating", "mean"),
    )

    dept["Avg_Performance_Rating"] = dept["Avg_Performance_Rating"].round(2)
    dept["Total_Overtime_Hours"] = dept["Total_Overtime_Hours"].round(1)

    dept = dept.rename(columns={
        "Attendance_Pct": "Attendance %",
        "Absenteeism_Pct": "Absenteeism %",
        "Avg_Working_Hours": "Average Working Hours",
        "Total_Overtime_Hours": "Total Overtime Hours",
        "Total_Late_Arrivals": "Total Late Arrivals",
        "Avg_Performance_Rating": "Average Performance Rating",
    })

    return dept.sort_values("Attendance %", ascending=False).reset_index(drop=True)


def headline_kpis(df: pd.DataFrame) -> dict:
    """The six figures shown as KPI cards, computed from whatever slice is passed."""
    present_hours = df.loc[df["Working Hours"] > 0, "Working Hours"]
    ratings = df["Performance Rating"].dropna()

    return {
        "total_employees": int(df["Employee ID"].nunique()),
        "present_days": int(df["Is Present"].sum()),
        "absent_days": int(df["Is Absent"].sum()),
        "leave_days": int(df["Is Leave"].sum()),
        "attendance_pct": float(df["Is Present"].mean() * 100) if len(df) else 0.0,
        "absenteeism_pct": float(df["Is Absent"].mean() * 100) if len(df) else 0.0,
        "avg_working_hours": float(present_hours.mean()) if len(present_hours) else 0.0,
        "avg_performance": float(ratings.mean()) if len(ratings) else float("nan"),
        "total_overtime": float(df["Overtime Hours"].sum()),
        "late_arrivals": int(df["Is Late"].sum()),
        "period_start": df["Date"].min() if len(df) else None,
        "period_end": df["Date"].max() if len(df) else None,
    }


def leave_breakdown(df: pd.DataFrame) -> pd.DataFrame:
    """Leave days by type, with shares."""
    leave = df[df["Attendance Status"] == "Leave"]
    if leave.empty:
        return pd.DataFrame(columns=["Leave Type", "Days", "Share %"])

    counts = leave["Leave Type"].value_counts().reset_index()
    counts.columns = ["Leave Type", "Days"]
    counts["Share %"] = (counts["Days"] / counts["Days"].sum() * 100).round(2)
    return counts


def top_attendance(df: pd.DataFrame, n: int = 10, ascending: bool = False) -> pd.DataFrame:
    """Best or worst attenders, from the employee summary."""
    summary = employee_summary(df)
    return summary.sort_values("Attendance Percentage", ascending=ascending).head(n)
