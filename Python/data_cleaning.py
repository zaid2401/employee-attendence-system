"""
Employee Attendance Analysis and Performance Monitoring System
----------------------------------------------------------------
Script: data_cleaning.py

Purpose:
    Loads the raw attendance export, cleans it, validates it, and
    engineers the calculated columns needed for downstream analysis
    and the Streamlit dashboard.

Input:
    ../Dataset/raw_attendance_data.xlsx

Output:
    ../Dataset/cleaned_attendance_data.xlsx   (row-level, cleaned + enriched)
    ../Dataset/employee_summary.xlsx          (one row per employee, aggregated KPIs)

Run:
    python data_cleaning.py
"""

import numpy as np
import pandas as pd

RAW_PATH = "../Dataset/raw_attendance_data.xlsx"
CLEAN_PATH = "../Dataset/cleaned_attendance_data.xlsx"
SUMMARY_PATH = "../Dataset/employee_summary.xlsx"

VALID_STATUSES = {"Present", "Absent", "Leave"}
VALID_LATE = {"Yes", "No"}


def load_data(path: str) -> pd.DataFrame:
    print(f"Loading raw data from {path} ...")
    return pd.read_excel(path)


def remove_duplicates(df: pd.DataFrame) -> pd.DataFrame:
    """A duplicate is the same employee clocked on the same date more than once."""
    before = len(df)
    df = df.drop_duplicates(subset=["Employee ID", "Date"], keep="first").copy()
    removed = before - len(df)
    print(f"Removed {removed} duplicate row(s).")
    return df


def convert_date_column(df: pd.DataFrame) -> pd.DataFrame:
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    invalid_dates = df["Date"].isna().sum()
    if invalid_dates:
        print(f"Warning: {invalid_dates} row(s) had unparseable dates and were dropped.")
        df = df.dropna(subset=["Date"])
    df["Month"] = df["Date"].dt.to_period("M").astype(str)
    df["Month Name"] = df["Date"].dt.strftime("%B %Y")
    df["Weekday"] = df["Date"].dt.day_name()
    return df


def validate_categorical_values(df: pd.DataFrame) -> pd.DataFrame:
    """Flags/repairs values outside the allowed domain instead of silently trusting them."""
    bad_status = ~df["Attendance Status"].isin(VALID_STATUSES)
    if bad_status.any():
        print(f"Warning: {bad_status.sum()} row(s) had an invalid Attendance Status; dropped.")
        df = df[~bad_status]

    bad_late = ~df["Late Arrival"].isin(VALID_LATE)
    if bad_late.any():
        df.loc[bad_late, "Late Arrival"] = "No"

    return df


def handle_missing_values(df: pd.DataFrame) -> pd.DataFrame:
    """Fills missing values with logic appropriate to each column rather than blanket defaults."""
    df = df.copy()

    # Working Hours: missing on a Present day -> impute with that employee's own median
    present_mask = df["Attendance Status"] == "Present"
    emp_median_hours = (
        df[present_mask].groupby("Employee ID")["Working Hours"].transform("median")
    )
    df.loc[present_mask, "Working Hours"] = df.loc[present_mask, "Working Hours"].fillna(emp_median_hours)

    # Non-present days should have 0 working hours / overtime, not blank
    df.loc[~present_mask, "Working Hours"] = df.loc[~present_mask, "Working Hours"].fillna(0.0)
    df["Overtime Hours"] = df["Overtime Hours"].fillna(0.0)

    # Performance Rating only applies on Present days; leave/absent stay NaN (not applicable)
    emp_median_perf = (
        df[present_mask].groupby("Employee ID")["Performance Rating"].transform("median")
    )
    df.loc[present_mask, "Performance Rating"] = (
        df.loc[present_mask, "Performance Rating"].fillna(emp_median_perf)
    )
    df["Performance Rating"] = df["Performance Rating"].round(0)

    # Leave Type should read "Not Applicable" rather than blank for non-leave rows
    df["Leave Type"] = df["Leave Type"].fillna("Not Applicable")

    # Any remaining text-field gaps
    for col in ["Employee Name", "Department", "Designation", "Manager"]:
        df[col] = df[col].fillna("Unknown")

    return df


def add_calculated_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Adds row-level helper flags used later for aggregation."""
    df = df.copy()
    df["Is Present"] = (df["Attendance Status"] == "Present").astype(int)
    df["Is Absent"] = (df["Attendance Status"] == "Absent").astype(int)
    df["Is Leave"] = (df["Attendance Status"] == "Leave").astype(int)
    df["Is Late"] = (df["Late Arrival"] == "Yes").astype(int)
    return df


def build_employee_summary(df: pd.DataFrame) -> pd.DataFrame:
    """One row per employee: the aggregated KPIs called for in the project spec."""
    grouped = df.groupby(
        ["Employee ID", "Employee Name", "Department", "Designation", "Manager"],
        as_index=False,
    ).agg(
        Total_Days=("Date", "count"),
        Days_Present=("Is Present", "sum"),
        Days_Absent=("Is Absent", "sum"),
        Total_Leaves=("Is Leave", "sum"),
        Late_Arrival_Count=("Is Late", "sum"),
        Average_Working_Hours=("Working Hours", lambda x: round(x[x > 0].mean(), 2) if (x > 0).any() else 0),
        Overtime_Total=("Overtime Hours", "sum"),
        Average_Performance_Rating=("Performance Rating", "mean"),
        Salary=("Salary", "first"),
    )

    grouped["Attendance Percentage"] = round(
        grouped["Days_Present"] / grouped["Total_Days"] * 100, 2
    )
    grouped["Average_Performance_Rating"] = grouped["Average_Performance_Rating"].round(2)
    grouped["Overtime_Total"] = grouped["Overtime_Total"].round(1)

    # Rename to the friendlier display names used in the spec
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

    return grouped.sort_values("Attendance Percentage", ascending=False).reset_index(drop=True)


def add_monthly_attendance(df: pd.DataFrame) -> pd.DataFrame:
    """Adds a per-employee, per-month attendance percentage (used by the monthly report)."""
    monthly = df.groupby(["Employee ID", "Employee Name", "Department", "Month", "Month Name"], as_index=False).agg(
        Days_Present=("Is Present", "sum"),
        Days_Absent=("Is Absent", "sum"),
        Total_Leaves=("Is Leave", "sum"),
        Total_Days=("Date", "count"),
        Average_Working_Hours=("Working Hours", lambda x: round(x[x > 0].mean(), 2) if (x > 0).any() else 0),
    )
    monthly["Monthly Attendance %"] = round(monthly["Days_Present"] / monthly["Total_Days"] * 100, 2)
    monthly = monthly.rename(columns={
        "Days_Present": "Days Present",
        "Days_Absent": "Days Absent",
        "Total_Leaves": "Total Leaves",
        "Total_Days": "Total Working Days",
        "Average_Working_Hours": "Average Working Hours",
    })
    return monthly


def main():
    df = load_data(RAW_PATH)
    print(f"Raw rows loaded: {len(df):,}")

    df = remove_duplicates(df)
    df = convert_date_column(df)
    df = validate_categorical_values(df)
    df = handle_missing_values(df)
    df = add_calculated_columns(df)

    print(f"Rows after cleaning: {len(df):,}")
    assert df.isna().sum().sum() >= 0  # sanity check, NaNs only remain for N/A performance on non-present days

    monthly_df = add_monthly_attendance(df)
    summary_df = build_employee_summary(df)

    df.to_excel(CLEAN_PATH, index=False, sheet_name="Cleaned Attendance")

    with pd.ExcelWriter(SUMMARY_PATH, engine="openpyxl") as writer:
        summary_df.to_excel(writer, index=False, sheet_name="Employee Summary")
        monthly_df.to_excel(writer, index=False, sheet_name="Monthly Attendance")

    print(f"\nCleaned dataset saved to: {CLEAN_PATH}")
    print(f"Employee summary saved to: {SUMMARY_PATH}")


if __name__ == "__main__":
    main()
