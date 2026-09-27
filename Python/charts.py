"""
Static chart rendering for reports and documentation.

The dashboard draws its own interactive charts with Plotly. This module
produces the PNG versions needed for printed reports and the README, using
matplotlib in headless mode so it runs without a display.

Charts are written to Images/, which holds generated output only and is
recreated on demand rather than kept in version control.
"""

from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")                    # headless: no GUI backend required

import matplotlib.pyplot as plt          # noqa: E402
import numpy as np                       # noqa: E402
import pandas as pd                      # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import metrics, statistics                      # noqa: E402
from app.config import IMAGES_DIR, AppConfig             # noqa: E402

BLUE, ORANGE, GREEN, PURPLE, RED, AMBER = (
    "#2a78d6", "#eb6834", "#1baf7a", "#6C4E9C", "#c83a2e", "#eda100"
)

plt.rcParams.update({
    "figure.figsize": (9, 5.5),
    "axes.titlesize": 13,
    "axes.titleweight": "bold",
    "axes.spines.top": False,
    "axes.spines.right": False,
})


def _save(fig, name: str) -> Path:
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    path = IMAGES_DIR / f"{name}.png"
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


def _bar(series: pd.Series, title: str, ylabel: str, colour: str, name: str) -> Path:
    fig, ax = plt.subplots()
    series.plot(kind="bar", ax=ax, color=colour)
    ax.set_title(title)
    ax.set_ylabel(ylabel)
    ax.set_xlabel("")
    plt.xticks(rotation=30, ha="right")
    return _save(fig, name)


def render_all(clean_df: pd.DataFrame, summary: pd.DataFrame,
               risk: pd.DataFrame, config: AppConfig) -> list[Path]:
    """Renders every chart and returns the paths written."""
    written: list[Path] = []

    # 1 - attendance by department
    written.append(_bar(
        clean_df.groupby("Department")["Is Present"].mean().mul(100).round(1)
        .sort_values(ascending=False),
        "Department-wise Attendance Percentage", "Attendance %", BLUE,
        "01_department_wise_attendance"))

    # 2 - monthly trend
    trend = clean_df.groupby("Month")["Is Present"].mean().mul(100).round(1)
    fig, ax = plt.subplots()
    trend.plot(kind="line", marker="o", ax=ax, color=BLUE)
    ax.set_title("Monthly Attendance Trend")
    ax.set_ylabel("Attendance %")
    ax.set_xlabel("Month")
    written.append(_save(fig, "02_monthly_attendance_trend"))

    # 3 - average working hours
    present = clean_df[clean_df["Is Present"] == 1]
    written.append(_bar(
        present.groupby("Department")["Working Hours"].mean().round(2)
        .sort_values(ascending=False),
        "Average Working Hours by Department", "Average Working Hours", GREEN,
        "03_average_working_hours"))

    # 4 - leave distribution
    leave = metrics.leave_breakdown(clean_df)
    fig, ax = plt.subplots()
    if leave.empty:
        ax.text(0.5, 0.5, "No leave records", ha="center", va="center")
        ax.axis("off")
    else:
        ax.pie(leave["Days"], labels=leave["Leave Type"], autopct="%1.1f%%", startangle=90)
        ax.set_title("Leave Type Distribution")
    written.append(_save(fig, "04_leave_type_distribution"))

    # 5 - performance distribution
    ratings = clean_df["Performance Rating"].dropna()
    fig, ax = plt.subplots()
    if ratings.empty:
        ax.text(0.5, 0.5, "No performance ratings", ha="center", va="center")
        ax.axis("off")
    else:
        ratings.value_counts().sort_index().plot(kind="bar", ax=ax, color=ORANGE)
        ax.set_title("Performance Rating Distribution")
        ax.set_xlabel("Rating")
        ax.set_ylabel("Records")
        plt.xticks(rotation=0)
    written.append(_save(fig, "05_performance_rating_distribution"))

    # 6 - salary distribution
    fig, ax = plt.subplots()
    if summary["Salary"].notna().any():
        summary.boxplot(column="Salary", by="Department", ax=ax, rot=30)
        ax.set_title("Salary Distribution by Department")
        ax.set_ylabel("Salary")
        plt.suptitle("")
    else:
        ax.text(0.5, 0.5, "No salary data", ha="center", va="center")
        ax.axis("off")
    written.append(_save(fig, "06_salary_distribution_by_department"))

    # 7 - late arrivals (per employee, to avoid confounding with headcount)
    late = clean_df.groupby("Department").agg(
        total=("Is Late", "sum"), employees=("Employee ID", "nunique"))
    written.append(_bar(
        (late["total"] / late["employees"]).round(1).sort_values(ascending=False),
        "Late Arrivals per Employee by Department", "Late arrivals per employee",
        RED, "07_late_arrivals_by_department"))

    # 8 - overtime
    written.append(_bar(
        clean_df.groupby("Department")["Overtime Hours"].sum().sort_values(ascending=False),
        "Overtime Hours by Department", "Total Overtime Hours", PURPLE,
        "08_overtime_by_department"))

    # 9 - performance by department
    written.append(_bar(
        clean_df.groupby("Department")["Performance Rating"].mean().round(2)
        .sort_values(ascending=False),
        "Average Performance Rating by Department", "Average Rating", GREEN,
        "09_top_performing_departments"))

    # 10 - highest absenteeism
    top_absent = summary.nlargest(10, "Days Absent")
    fig, ax = plt.subplots()
    ax.barh(top_absent["Employee Name"], top_absent["Days Absent"], color=RED)
    ax.invert_yaxis()
    ax.set_title("Top 10 Employees by Absenteeism")
    ax.set_xlabel("Days Absent")
    written.append(_save(fig, "10_top_absenteeism_employees"))

    # 11 - attendance vs performance
    valid = summary.dropna(subset=["Attendance Percentage", "Average Performance Rating"])
    fig, ax = plt.subplots()
    if len(valid) > 2:
        r = valid["Attendance Percentage"].corr(valid["Average Performance Rating"])
        ax.scatter(valid["Attendance Percentage"], valid["Average Performance Rating"],
                   alpha=0.6, color=BLUE)
        ax.set_title(f"Attendance vs Performance (r = {r:.2f})")
        ax.set_xlabel("Attendance %")
        ax.set_ylabel("Average Performance Rating")
    else:
        ax.text(0.5, 0.5, "Insufficient data", ha="center", va="center")
        ax.axis("off")
    written.append(_save(fig, "11_attendance_vs_performance_correlation"))

    # 12 - correlation heatmap
    matrix = statistics.correlation_matrix(summary)
    fig, ax = plt.subplots(figsize=(9, 7.5))
    if matrix.shape[0] >= 2:
        image = ax.imshow(matrix.values, cmap="RdBu_r", vmin=-1, vmax=1)
        labels = list(matrix.columns)
        ax.set_xticks(range(len(labels)))
        ax.set_yticks(range(len(labels)))
        ax.set_xticklabels(labels, rotation=45, ha="right", fontsize=9)
        ax.set_yticklabels(labels, fontsize=9)
        for i in range(len(labels)):
            for j in range(len(labels)):
                value = matrix.values[i, j]
                ax.text(j, i, f"{value:.2f}", ha="center", va="center", fontsize=9,
                        color="white" if abs(value) > 0.55 else "black")
        ax.set_title("Correlation Matrix of Key HR Variables", pad=15)
        fig.colorbar(image, ax=ax, shrink=0.8, label="Pearson r")
    else:
        ax.text(0.5, 0.5, "Insufficient variables", ha="center", va="center")
        ax.axis("off")
    written.append(_save(fig, "12_correlation_heatmap"))

    # 13 - Bradford bands
    order = ["Acceptable", "Concern", "Serious Concern", "Critical"]
    counts = risk["Bradford Band"].value_counts().reindex(order).fillna(0).astype(int)
    colours = [GREEN, AMBER, ORANGE, RED]
    fig, ax = plt.subplots()
    ax.bar(counts.index, counts.values, color=colours)
    ax.set_title("Employee Distribution by Bradford Factor Band")
    ax.set_ylabel("Number of Employees")
    for index, value in enumerate(counts.values):
        ax.text(index, value + 0.5, str(value), ha="center", fontweight="bold")
    written.append(_save(fig, "13_bradford_factor_distribution"))

    # 14 - cost by department
    fig, ax = plt.subplots(figsize=(10, 5.5))
    if risk["Salary"].notna().any():
        by_dept = (risk.groupby("Department")[["Cost of Absenteeism", "Overtime Cost"]]
                   .sum().sort_values("Overtime Cost", ascending=False))
        x = np.arange(len(by_dept))
        width = 0.38
        ax.bar(x - width / 2, by_dept["Cost of Absenteeism"], width,
               label="Absence Cost", color=RED)
        ax.bar(x + width / 2, by_dept["Overtime Cost"], width,
               label="Overtime Cost", color=PURPLE)
        ax.set_xticks(x)
        ax.set_xticklabels(by_dept.index, rotation=30, ha="right")
        ax.set_ylabel(f"Cost ({config.currency_symbol})")
        ax.set_title("Cost of Absenteeism and Overtime by Department")
        ax.legend()
    else:
        ax.text(0.5, 0.5, "No salary data - cost analysis unavailable",
                ha="center", va="center")
        ax.axis("off")
    written.append(_save(fig, "14_cost_of_absenteeism_by_department"))

    return written
