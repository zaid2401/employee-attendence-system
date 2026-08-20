"""
Employee Attendance Analysis and Performance Monitoring System
----------------------------------------------------------------
Script: analysis.py

Purpose:
    Performs exploratory data analysis (EDA) on the cleaned attendance
    dataset and saves chart images for the report and README.

Input:
    ../Dataset/cleaned_attendance_data.xlsx
    ../Dataset/employee_summary.xlsx

Output (all charts saved as PNG):
    ../Images/*.png

Run:
    python analysis.py
"""

import matplotlib
matplotlib.use("Agg")  # headless rendering, no GUI backend needed

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

CLEAN_PATH = "../Dataset/cleaned_attendance_data.xlsx"
SUMMARY_PATH = "../Dataset/employee_summary.xlsx"
IMAGES_DIR = "../Images"

plt.rcParams.update({
    "figure.figsize": (9, 5.5),
    "axes.titlesize": 13,
    "axes.titleweight": "bold",
    "axes.spines.top": False,
    "axes.spines.right": False,
})


def save_fig(fig, name):
    path = f"{IMAGES_DIR}/{name}.png"
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print(f"  saved {path}")


def department_wise_attendance(df: pd.DataFrame):
    print("Department-wise attendance...")
    pct = (
        df.groupby("Department")["Is Present"].mean().mul(100).round(1).sort_values(ascending=False)
    )
    fig, ax = plt.subplots()
    pct.plot(kind="bar", ax=ax, color="#2E5EAA")
    ax.set_ylabel("Attendance %")
    ax.set_title("Department-wise Attendance Percentage")
    ax.set_xlabel("")
    plt.xticks(rotation=30, ha="right")
    save_fig(fig, "01_department_wise_attendance")
    return pct


def monthly_attendance_trend(df: pd.DataFrame):
    print("Monthly attendance trend...")
    trend = df.groupby("Month")["Is Present"].mean().mul(100).round(1)
    fig, ax = plt.subplots()
    trend.plot(kind="line", marker="o", ax=ax, color="#2E5EAA")
    ax.set_ylabel("Attendance %")
    ax.set_title("Monthly Attendance Trend")
    ax.set_xlabel("Month")
    save_fig(fig, "02_monthly_attendance_trend")
    return trend


def average_working_hours(df: pd.DataFrame):
    print("Average working hours by department...")
    present = df[df["Attendance Status"] == "Present"]
    hours = present.groupby("Department")["Working Hours"].mean().round(2).sort_values(ascending=False)
    fig, ax = plt.subplots()
    hours.plot(kind="bar", ax=ax, color="#4FA37D")
    ax.set_ylabel("Average Working Hours")
    ax.set_title("Average Working Hours by Department")
    ax.set_xlabel("")
    plt.xticks(rotation=30, ha="right")
    save_fig(fig, "03_average_working_hours")
    return hours


def leave_analysis(df: pd.DataFrame):
    print("Leave type distribution...")
    leaves = df[df["Attendance Status"] == "Leave"]["Leave Type"].value_counts()
    fig, ax = plt.subplots()
    ax.pie(leaves.values, labels=leaves.index, autopct="%1.1f%%", startangle=90)
    ax.set_title("Leave Type Distribution")
    save_fig(fig, "04_leave_type_distribution")
    return leaves


def performance_rating_analysis(df: pd.DataFrame):
    print("Performance rating distribution...")
    ratings = df["Performance Rating"].dropna().value_counts().sort_index()
    fig, ax = plt.subplots()
    ratings.plot(kind="bar", ax=ax, color="#C9782E")
    ax.set_xlabel("Performance Rating (1-5)")
    ax.set_ylabel("Number of Records")
    ax.set_title("Performance Rating Distribution")
    plt.xticks(rotation=0)
    save_fig(fig, "05_performance_rating_distribution")
    return ratings


def salary_distribution(summary_df: pd.DataFrame):
    print("Salary distribution by department...")
    fig, ax = plt.subplots()
    summary_df.boxplot(column="Salary", by="Department", ax=ax, rot=30)
    ax.set_title("Salary Distribution by Department")
    ax.set_ylabel("Salary")
    plt.suptitle("")
    save_fig(fig, "06_salary_distribution_by_department")


def late_arrivals_analysis(df: pd.DataFrame):
    print("Late arrivals by department...")
    late = df.groupby("Department")["Is Late"].sum().sort_values(ascending=False)
    fig, ax = plt.subplots()
    late.plot(kind="bar", ax=ax, color="#B23A48")
    ax.set_ylabel("Late Arrival Count")
    ax.set_title("Late Arrivals by Department")
    ax.set_xlabel("")
    plt.xticks(rotation=30, ha="right")
    save_fig(fig, "07_late_arrivals_by_department")
    return late


def overtime_analysis(df: pd.DataFrame):
    print("Overtime hours by department...")
    ot = df.groupby("Department")["Overtime Hours"].sum().sort_values(ascending=False)
    fig, ax = plt.subplots()
    ot.plot(kind="bar", ax=ax, color="#6C4E9C")
    ax.set_ylabel("Total Overtime Hours")
    ax.set_title("Overtime Hours by Department")
    ax.set_xlabel("")
    plt.xticks(rotation=30, ha="right")
    save_fig(fig, "08_overtime_by_department")
    return ot


def top_performing_departments(df: pd.DataFrame):
    print("Top performing departments...")
    perf = df.groupby("Department")["Performance Rating"].mean().round(2).sort_values(ascending=False)
    fig, ax = plt.subplots()
    perf.plot(kind="bar", ax=ax, color="#2E8B84")
    ax.set_ylabel("Average Performance Rating")
    ax.set_title("Top Performing Departments")
    ax.set_xlabel("")
    plt.xticks(rotation=30, ha="right")
    save_fig(fig, "09_top_performing_departments")
    return perf


def highest_absenteeism_employees(summary_df: pd.DataFrame, top_n=10):
    print("Employees with highest absenteeism...")
    top_absent = summary_df.sort_values("Days Absent", ascending=False).head(top_n)
    fig, ax = plt.subplots()
    ax.barh(top_absent["Employee Name"], top_absent["Days Absent"], color="#D9534F")
    ax.invert_yaxis()
    ax.set_xlabel("Days Absent")
    ax.set_title(f"Top {top_n} Employees by Absenteeism")
    save_fig(fig, "10_top_absenteeism_employees")
    return top_absent


def attendance_performance_correlation(summary_df: pd.DataFrame):
    print("Correlation between attendance and performance...")
    corr = summary_df["Attendance Percentage"].corr(summary_df["Average Performance Rating"])
    fig, ax = plt.subplots()
    ax.scatter(summary_df["Attendance Percentage"], summary_df["Average Performance Rating"],
               alpha=0.6, color="#2E5EAA")
    ax.set_xlabel("Attendance Percentage")
    ax.set_ylabel("Average Performance Rating")
    ax.set_title(f"Attendance vs Performance (Correlation = {corr:.2f})")
    save_fig(fig, "11_attendance_vs_performance_correlation")
    return corr


def main():
    print("Loading cleaned data...")
    df = pd.read_excel(CLEAN_PATH)
    summary_df = pd.read_excel(SUMMARY_PATH, sheet_name="Employee Summary")

    dept_attendance = department_wise_attendance(df)
    monthly_trend = monthly_attendance_trend(df)
    avg_hours = average_working_hours(df)
    leave_dist = leave_analysis(df)
    perf_dist = performance_rating_analysis(df)
    salary_distribution(summary_df)
    late_by_dept = late_arrivals_analysis(df)
    ot_by_dept = overtime_analysis(df)
    top_depts = top_performing_departments(df)
    top_absent = highest_absenteeism_employees(summary_df)
    corr = attendance_performance_correlation(summary_df)

    print("\n=== EDA SUMMARY ===")
    print(f"Overall attendance %: {df['Is Present'].mean() * 100:.2f}%")
    print(f"Best attending department: {dept_attendance.idxmax()} ({dept_attendance.max()}%)")
    print(f"Best performing department: {top_depts.idxmax()} (rating {top_depts.max()})")
    print(f"Attendance-Performance correlation: {corr:.3f}")
    print(f"\nAll charts saved to {IMAGES_DIR}/")


if __name__ == "__main__":
    main()
