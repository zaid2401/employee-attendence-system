"""
Business impact: Bradford Factor, cost modelling and risk scoring.

This is the layer that translates attendance statistics into the two
things management acts on -- a rupee figure and a named list of people.

Every threshold and rate comes from AppConfig rather than being hard-coded,
because the credibility of a cost model rests entirely on whether its
assumptions can be inspected and challenged.

All scoring is rule-based. That is a design decision, not a shortcoming:
an employee flagged by this system can be shown precisely which rules
fired and why, which a black-box model cannot offer.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .config import AppConfig


# ----------------------------------------------------------------------
# Bradford Factor
# ----------------------------------------------------------------------

def bradford_bands(config: AppConfig) -> list[tuple[float, float, str, str]]:
    """Trigger bands as (low, high, label, recommended action)."""
    return [
        (0, config.bradford_concern - 1, "Acceptable",
         "No action required"),
        (config.bradford_concern, config.bradford_serious - 1, "Concern",
         "Informal discussion with line manager"),
        (config.bradford_serious, config.bradford_critical - 1, "Serious Concern",
         "Formal attendance review / written warning"),
        (config.bradford_critical, np.inf, "Critical",
         "Final warning / occupational health referral"),
    ]


def count_absence_spells(absent_flags: np.ndarray) -> int:
    """Counts runs of consecutive absent days.

    A spell is a transition from not-absent to absent. Prepending a zero
    means a record that opens with an absence is counted correctly.
    """
    if len(absent_flags) == 0:
        return 0
    padded = np.concatenate(([0], np.asarray(absent_flags, dtype=int)))
    return int(np.sum(np.diff(padded) == 1))


def bradford_factor(df: pd.DataFrame, config: AppConfig) -> pd.DataFrame:
    """Bradford Factor = S squared x D, per employee.

    S is the number of separate absence spells, D the total days absent.
    Squaring S makes the index rise steeply with frequency: ten separate
    one-day absences score 1,000 while one ten-day absence scores 10.
    The reasoning is operational -- scattered unplanned absence is far
    harder to schedule around than a single planned block.
    """
    df = df.sort_values(["Employee ID", "Date"])
    bands = bradford_bands(config)
    records = []

    for employee_id, group in df.groupby("Employee ID", sort=False):
        flags = (group["Attendance Status"] == "Absent").to_numpy(dtype=int)
        days_absent = int(flags.sum())
        spells = count_absence_spells(flags)
        score = (spells ** 2) * days_absent

        band, action = bands[0][2], bands[0][3]
        for low, high, label, recommended in bands:
            if low <= score <= high:
                band, action = label, recommended
                break

        records.append({
            "Employee ID": employee_id,
            "Absence Spells (S)": spells,
            "Days Absent (D)": days_absent,
            "Bradford Factor": score,
            "Bradford Band": band,
            "Recommended Action": action,
        })

    return pd.DataFrame(records)


# ----------------------------------------------------------------------
# Cost model
# ----------------------------------------------------------------------

def cost_impact(summary: pd.DataFrame, config: AppConfig,
                period_months: float) -> pd.DataFrame:
    """Attaches wage, absence cost and overtime cost to the employee summary.

    Absence cost is wages paid for days that produced no output. Overtime
    cost is a direct cash outflow at the configured statutory premium.

    Returns the frame with cost columns as NaN when salary is unavailable,
    so the rest of the analysis still runs on a file with no Salary column.
    """
    out = summary.copy()

    out["Daily Wage"] = config.daily_wage(out["Salary"]).round(2)
    out["Hourly Wage"] = config.hourly_wage(out["Salary"]).round(2)

    out["Cost of Absenteeism"] = (out["Days Absent"] * out["Daily Wage"]).round(2)
    out["Overtime Cost"] = (
        out["Overtime Total"] * out["Hourly Wage"] * config.overtime_multiplier
    ).round(2)
    out["Total Cost Impact"] = (
        out["Cost of Absenteeism"].fillna(0) + out["Overtime Cost"].fillna(0)
    ).round(2)

    # Annualise so the figure is comparable with yearly HR budgets.
    scale = (12.0 / period_months) if period_months and period_months > 0 else 0.0
    out["Annualised Cost Impact"] = (out["Total Cost Impact"] * scale).round(2)

    # Where salary was missing the cost is unknown, not zero.
    no_salary = out["Salary"].isna()
    for column in ("Cost of Absenteeism", "Overtime Cost",
                   "Total Cost Impact", "Annualised Cost Impact"):
        out.loc[no_salary, column] = np.nan

    return out


# ----------------------------------------------------------------------
# Risk scoring
# ----------------------------------------------------------------------

def risk_score(df: pd.DataFrame, config: AppConfig) -> pd.DataFrame:
    """Additive, rule-based risk score.

    Thresholds are the organisation's own quartiles rather than absolute
    numbers, so the model self-calibrates to whatever workforce it is
    applied to instead of relying on figures borrowed from another company.
    """
    out = df.copy()

    attendance_p25 = out["Attendance Percentage"].quantile(0.25)
    overtime_p75 = out["Overtime Total"].quantile(0.75)
    late_p75 = out["Late Arrival Count"].quantile(0.75)

    score = pd.Series(0, index=out.index, dtype=int)
    reasons = pd.Series("", index=out.index, dtype=object)

    def apply_rule(mask: pd.Series, points: int, label: str):
        nonlocal score, reasons
        mask = mask.fillna(False)
        score = score + mask.astype(int) * points
        reasons = reasons + np.where(mask, label + "; ", "")

    # Rule 1 - chronic absenteeism, relative to this workforce
    apply_rule(out["Attendance Percentage"] < attendance_p25,
               config.risk_weight_low_attendance, "Low attendance")

    # Rule 2 - disruptive absence pattern, above the formal-warning trigger
    if "Bradford Factor" in out.columns:
        apply_rule(out["Bradford Factor"] >= config.bradford_serious,
                   config.risk_weight_bradford, "High Bradford Factor")

    # Rule 3 - underperformance against the configured scale
    apply_rule(out["Average Performance Rating"] < config.performance_concern_threshold,
               config.risk_weight_performance, "Below-par performance")

    # Rule 4 - sustained excess overtime, read as a burnout signal rather
    # than as commitment (Job Demands-Resources model)
    apply_rule(out["Overtime Total"] > overtime_p75,
               config.risk_weight_overtime, "Excess overtime (burnout risk)")

    # Rule 5 - habitual lateness, an early withdrawal indicator
    apply_rule(out["Late Arrival Count"] > late_p75,
               config.risk_weight_lateness, "Frequent late arrivals")

    out["Risk Score"] = score.clip(0, 100)
    out["Risk Factors"] = reasons.str.rstrip("; ").replace("", "None")

    out["Risk Category"] = pd.cut(
        out["Risk Score"],
        bins=[-1, config.risk_medium_threshold - 1, config.risk_high_threshold - 1, 100],
        labels=["Low", "Medium", "High"],
    )

    return out


# ----------------------------------------------------------------------
# Roll-ups and business case
# ----------------------------------------------------------------------

def department_cost_summary(risk_df: pd.DataFrame) -> pd.DataFrame:
    """Department-level cost leakage -- the view a CFO or CHRO asks for."""
    dept = risk_df.groupby("Department", as_index=False).agg(
        Headcount=("Employee ID", "count"),
        Avg_Attendance=("Attendance Percentage", "mean"),
        Avg_Absenteeism=("Absenteeism Rate %", "mean"),
        Absence_Cost=("Cost of Absenteeism", "sum"),
        Overtime_Cost=("Overtime Cost", "sum"),
        Total_Cost=("Total Cost Impact", "sum"),
        Annualised=("Annualised Cost Impact", "sum"),
        High_Risk=("Risk Category", lambda x: int((x == "High").sum())),
    )

    for column in ("Avg_Attendance", "Avg_Absenteeism", "Absence_Cost",
                   "Overtime_Cost", "Total_Cost", "Annualised"):
        dept[column] = dept[column].round(2)

    dept["Cost per Employee"] = (dept["Total_Cost"] / dept["Headcount"]).round(2)

    dept = dept.rename(columns={
        "Avg_Attendance": "Average Attendance %",
        "Avg_Absenteeism": "Average Absenteeism %",
        "Absence_Cost": "Absence Cost",
        "Overtime_Cost": "Overtime Cost",
        "Total_Cost": "Total Cost Impact",
        "Annualised": "Annualised Cost",
        "High_Risk": "High-Risk Employees",
    })

    return dept.sort_values("Total Cost Impact", ascending=False).reset_index(drop=True)


def intervention_business_case(risk_df: pd.DataFrame, config: AppConfig,
                               period_months: float) -> pd.DataFrame:
    """Costed business case for an attendance-improvement programme.

    Deliberately models a modest target so the resulting ROI is defensible
    to a finance committee rather than being an optimistic projection.
    """
    total_days = float(risk_df["Total Working Days"].sum())
    avg_daily_wage = float(risk_df["Daily Wage"].mean(skipna=True))
    headcount = len(risk_df)
    symbol = config.currency_symbol

    if np.isnan(avg_daily_wage):
        return pd.DataFrame([
            ("Status", "Not available - the uploaded file has no Salary column."),
        ], columns=["Metric", "Value"])

    days_recovered = total_days * (config.target_improvement_pp / 100.0)
    gross_saving = days_recovered * avg_daily_wage
    programme_cost = headcount * config.programme_cost_per_employee
    net_saving = gross_saving - programme_cost
    roi = (net_saving / programme_cost * 100) if programme_cost else 0.0
    scale = (12.0 / period_months) if period_months and period_months > 0 else 0.0

    return pd.DataFrame([
        ("Target attendance improvement", f"{config.target_improvement_pp:.1f} percentage points"),
        ("Employees covered", f"{headcount:,}"),
        ("Productive days recovered", f"{days_recovered:,.0f} days"),
        ("Gross saving", f"{symbol}{gross_saving:,.0f}"),
        ("Programme cost", f"{symbol}{programme_cost:,.0f}"),
        ("Net saving", f"{symbol}{net_saving:,.0f}"),
        ("Return on Investment", f"{roi:,.1f}%"),
        ("Annualised net saving", f"{symbol}{net_saving * scale:,.0f}"),
    ], columns=["Metric", "Value"])


def period_months(df: pd.DataFrame) -> float:
    """Length of the dataset in months, used to annualise costs.

    Derived from the data rather than assumed, so an upload covering three
    weeks or two years annualises correctly.
    """
    if df.empty or df["Date"].isna().all():
        return 0.0
    span_days = (df["Date"].max() - df["Date"].min()).days + 1
    return max(span_days / 30.44, 0.1)          # mean days per month


def build_risk_register(clean_df: pd.DataFrame, summary: pd.DataFrame,
                        config: AppConfig) -> pd.DataFrame:
    """Full pipeline: Bradford, then costs, then risk scoring, merged."""
    months = period_months(clean_df)
    bradford = bradford_factor(clean_df, config)
    costed = cost_impact(summary, config, months)
    merged = costed.merge(bradford, on="Employee ID", how="left")
    return risk_score(merged, config)


REGISTER_COLUMNS = [
    "Employee ID", "Employee Name", "Department", "Designation", "Manager",
    "Attendance Percentage", "Absenteeism Rate %", "Days Absent",
    "Absence Spells (S)", "Bradford Factor", "Bradford Band",
    "Average Performance Rating", "Overtime Total",
    "Cost of Absenteeism", "Overtime Cost", "Total Cost Impact",
    "Risk Score", "Risk Category", "Risk Factors", "Recommended Action",
]


def register_view(risk_df: pd.DataFrame) -> pd.DataFrame:
    """The risk register restricted to display columns that actually exist."""
    columns = [c for c in REGISTER_COLUMNS if c in risk_df.columns]
    return risk_df[columns].sort_values("Risk Score", ascending=False).reset_index(drop=True)
