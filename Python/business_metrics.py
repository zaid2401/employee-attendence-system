"""
Employee Attendance Analysis and Performance Monitoring System
----------------------------------------------------------------
Script: business_metrics.py

Purpose:
    Translates attendance statistics into the financial and managerial
    language that decision-makers actually act on. Descriptive charts
    tell HR *what happened*; this module tells management *what it cost*
    and *who needs intervention*.

    Metrics implemented:
      1. Bradford Factor      - the UK/industry-standard absenteeism index
      2. Absenteeism Rate     - standard HR formula
      3. Cost of Absenteeism  - direct salary cost of unproductive days
      4. Overtime Cost        - computed at statutory 2x ordinary wage
      5. Employee Risk Score  - transparent, rule-based flagging
      6. Intervention ROI     - projected savings from a target improvement

    All scoring is RULE-BASED and fully auditable. No machine learning is
    used, so any figure here can be traced back to an explicit business
    rule that HR can challenge, amend, or defend in an appraisal meeting.

Key assumptions (stated explicitly so they can be revised per company):
    - 22 working days per month
    - 8 standard working hours per day
    - Overtime paid at 2.0x ordinary wage (Factories Act, 1948, Sec. 59)
    - Salary field is MONTHLY gross, in INR

Input:
    ../Dataset/cleaned_attendance_data.xlsx
    ../Dataset/employee_summary.xlsx

Output:
    ../Reports/Business_Impact_Analysis.xlsx
    ../Images/13_bradford_factor_distribution.png
    ../Images/14_cost_of_absenteeism_by_department.png

Run:
    python business_metrics.py
"""

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

CLEAN_PATH = "../Dataset/cleaned_attendance_data.xlsx"
SUMMARY_PATH = "../Dataset/employee_summary.xlsx"
OUTPUT_PATH = "../Reports/Business_Impact_Analysis.xlsx"
IMAGES_DIR = "../Images"

# --- Business assumptions (single source of truth; edit here to re-cost) ---
WORKING_DAYS_PER_MONTH = 22
STANDARD_HOURS_PER_DAY = 8
OVERTIME_MULTIPLIER = 2.0       # statutory rate under the Factories Act, 1948
STUDY_PERIOD_MONTHS = 6

# Bradford Factor action thresholds (widely used HR trigger points)
BRADFORD_BANDS = [
    (0, 50, "Acceptable", "No action required"),
    (51, 124, "Concern", "Informal discussion with line manager"),
    (125, 449, "Serious Concern", "Formal written warning / attendance review"),
    (450, np.inf, "Critical", "Final warning / occupational health referral"),
]


# ---------------------------------------------------------------------------
# 1. Bradford Factor
# ---------------------------------------------------------------------------

def calculate_bradford_factor(df: pd.DataFrame) -> pd.DataFrame:
    """Bradford Factor = S^2 x D

    where S = number of separate absence SPELLS and D = total days absent.

    The formula deliberately penalises frequent short absences far more
    heavily than a single long absence, on the HR reasoning that
    unpredictable one-day absences are more disruptive to operations than
    one planned, extended absence. An employee with 10 one-day absences
    scores 1,000; an employee absent once for 10 straight days scores 10.
    """
    print("[1] Calculating Bradford Factor...")
    df = df.sort_values(["Employee ID", "Date"]).copy()
    df["Is Absent Flag"] = (df["Attendance Status"] == "Absent").astype(int)

    records = []
    for emp_id, group in df.groupby("Employee ID"):
        absent_flags = group["Is Absent Flag"].values
        total_days_absent = int(absent_flags.sum())

        # A "spell" is a run of consecutive absent days. Counting transitions
        # from present(0) to absent(1) gives the number of distinct spells.
        spells = int(np.sum((absent_flags == 1) & (np.roll(absent_flags, 1) == 0)))
        if len(absent_flags) > 0 and absent_flags[0] == 1:
            # np.roll wraps the last element around; correct for that edge case
            spells = int(np.sum(np.diff(np.concatenate(([0], absent_flags))) == 1))

        bradford = (spells ** 2) * total_days_absent

        band, action = "Acceptable", "No action required"
        for low, high, band_name, band_action in BRADFORD_BANDS:
            if low <= bradford <= high:
                band, action = band_name, band_action
                break

        records.append({
            "Employee ID": emp_id,
            "Absence Spells (S)": spells,
            "Days Absent (D)": total_days_absent,
            "Bradford Factor": bradford,
            "Bradford Band": band,
            "Recommended Action": action,
        })

    return pd.DataFrame(records)


# ---------------------------------------------------------------------------
# 2 & 3. Cost model
# ---------------------------------------------------------------------------

def calculate_cost_impact(summary_df: pd.DataFrame) -> pd.DataFrame:
    """Converts absence and overtime into rupee figures management can act on."""
    print("[2] Calculating financial impact...")
    cost = summary_df.copy()

    cost["Daily Wage"] = (cost["Salary"] / WORKING_DAYS_PER_MONTH).round(2)
    cost["Hourly Wage"] = (cost["Daily Wage"] / STANDARD_HOURS_PER_DAY).round(2)

    # Absenteeism rate: the standard HR formula, expressed as a percentage
    cost["Absenteeism Rate %"] = (
        cost["Days Absent"] / cost["Total Working Days"] * 100
    ).round(2)

    # Direct cost: the company pays wages for days that produced no output
    cost["Cost of Absenteeism"] = (cost["Days Absent"] * cost["Daily Wage"]).round(2)

    # Overtime is a real cash outflow, charged at the statutory premium rate
    cost["Overtime Cost"] = (
        cost["Overtime Total"] * cost["Hourly Wage"] * OVERTIME_MULTIPLIER
    ).round(2)

    cost["Total Cost Impact"] = (cost["Cost of Absenteeism"] + cost["Overtime Cost"]).round(2)

    # Annualised so the figure is comparable to yearly HR budgets
    cost["Annualised Cost Impact"] = (
        cost["Total Cost Impact"] * (12 / STUDY_PERIOD_MONTHS)
    ).round(2)

    return cost


# ---------------------------------------------------------------------------
# 4. Rule-based employee risk scoring
# ---------------------------------------------------------------------------

def calculate_risk_score(df: pd.DataFrame) -> pd.DataFrame:
    """Transparent, additive risk score out of 100.

    Each component is a business rule an HR manager can defend in a
    conversation with an employee. Thresholds are relative to the company's
    own distribution (quartiles) rather than arbitrary absolute numbers, so
    the model self-calibrates to whatever workforce it is applied to.
    """
    print("[3] Scoring employee risk (rule-based)...")
    risk = df.copy()

    attendance_p25 = risk["Attendance Percentage"].quantile(0.25)
    overtime_p75 = risk["Overtime Total"].quantile(0.75)
    late_p75 = risk["Late Arrival Count"].quantile(0.75)

    score = pd.Series(0, index=risk.index, dtype=int)
    reasons = pd.Series("", index=risk.index, dtype=object)

    def add_rule(mask, points, label):
        nonlocal score, reasons
        score = score + mask.astype(int) * points
        reasons = reasons + np.where(mask, label + "; ", "")

    # Rule 1 - Chronic absenteeism (bottom quartile of attendance)
    add_rule(risk["Attendance Percentage"] < attendance_p25, 30, "Low attendance")

    # Rule 2 - Bradford Factor above the formal-warning trigger
    add_rule(risk["Bradford Factor"] >= 125, 25, "High Bradford Factor")

    # Rule 3 - Underperformance against the company's own rating scale
    add_rule(risk["Average Performance Rating"] < 3.0, 20, "Below-par performance")

    # Rule 4 - Sustained excess overtime, treated as a burnout indicator
    add_rule(risk["Overtime Total"] > overtime_p75, 15, "Excess overtime (burnout risk)")

    # Rule 5 - Habitual lateness, an early engagement warning sign
    add_rule(risk["Late Arrival Count"] > late_p75, 10, "Frequent late arrivals")

    risk["Risk Score"] = score.clip(0, 100)
    risk["Risk Factors"] = reasons.str.rstrip("; ").replace("", "None")

    risk["Risk Category"] = pd.cut(
        risk["Risk Score"],
        bins=[-1, 20, 45, 100],
        labels=["Low", "Medium", "High"],
    )

    return risk


# ---------------------------------------------------------------------------
# 5. Department roll-up and intervention ROI
# ---------------------------------------------------------------------------

def department_cost_summary(risk_df: pd.DataFrame) -> pd.DataFrame:
    """Department-level cost leakage, the view a CFO or CHRO would ask for."""
    print("[4] Building department cost summary...")
    dept = risk_df.groupby("Department", as_index=False).agg(
        Headcount=("Employee ID", "count"),
        Avg_Attendance=("Attendance Percentage", "mean"),
        Avg_Absenteeism_Rate=("Absenteeism Rate %", "mean"),
        Total_Absence_Cost=("Cost of Absenteeism", "sum"),
        Total_Overtime_Cost=("Overtime Cost", "sum"),
        Total_Cost_Impact=("Total Cost Impact", "sum"),
        Annualised_Cost=("Annualised Cost Impact", "sum"),
        High_Risk_Employees=("Risk Category", lambda x: (x == "High").sum()),
    )

    for col in dept.columns:
        if dept[col].dtype.kind == "f":
            dept[col] = dept[col].round(2)

    dept["Cost per Employee"] = (dept["Total_Cost_Impact"] / dept["Headcount"]).round(2)

    dept = dept.rename(columns={
        "Avg_Attendance": "Average Attendance %",
        "Avg_Absenteeism_Rate": "Average Absenteeism Rate %",
        "Total_Absence_Cost": "Total Absence Cost (INR)",
        "Total_Overtime_Cost": "Total Overtime Cost (INR)",
        "Total_Cost_Impact": "Total Cost Impact (INR)",
        "Annualised_Cost": "Annualised Cost (INR)",
        "High_Risk_Employees": "High-Risk Employees",
        "Cost per Employee": "Cost per Employee (INR)",
    })

    return dept.sort_values("Total Cost Impact (INR)", ascending=False)


def intervention_roi(risk_df: pd.DataFrame, target_improvement_pp=2.0,
                     programme_cost_per_employee=1500) -> pd.DataFrame:
    """Business case for an attendance-improvement programme.

    Models a modest, realistic target (a 2 percentage-point lift in
    attendance) rather than an optimistic one, so the resulting ROI is
    defensible to a finance committee.
    """
    print("[5] Modelling intervention ROI...")
    total_days = risk_df["Total Working Days"].sum()
    avg_daily_wage = risk_df["Daily Wage"].mean()
    headcount = len(risk_df)

    days_recovered = total_days * (target_improvement_pp / 100)
    gross_saving = days_recovered * avg_daily_wage
    programme_cost = headcount * programme_cost_per_employee
    net_saving = gross_saving - programme_cost
    roi_pct = (net_saving / programme_cost * 100) if programme_cost else 0

    annualised_net = net_saving * (12 / STUDY_PERIOD_MONTHS)

    rows = [
        ("Target attendance improvement", f"{target_improvement_pp:.1f} percentage points"),
        ("Employees covered", f"{headcount}"),
        ("Productive days recovered (6 months)", f"{days_recovered:,.0f} days"),
        ("Gross saving (6 months)", f"INR {gross_saving:,.0f}"),
        ("Programme cost", f"INR {programme_cost:,.0f}"),
        ("Net saving (6 months)", f"INR {net_saving:,.0f}"),
        ("Return on Investment (ROI)", f"{roi_pct:,.1f}%"),
        ("Annualised net saving", f"INR {annualised_net:,.0f}"),
    ]
    return pd.DataFrame(rows, columns=["Metric", "Value"])


# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------

def plot_bradford_distribution(risk_df: pd.DataFrame):
    band_counts = risk_df["Bradford Band"].value_counts()
    order = [b[2] for b in BRADFORD_BANDS if b[2] in band_counts.index]
    band_counts = band_counts.reindex(order)

    colors = {"Acceptable": "#4FA37D", "Concern": "#E0A458",
              "Serious Concern": "#C9782E", "Critical": "#B23A48"}

    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.bar(band_counts.index, band_counts.values,
           color=[colors.get(b, "#2E5EAA") for b in band_counts.index])
    ax.set_ylabel("Number of Employees")
    ax.set_title("Employee Distribution by Bradford Factor Band", fontweight="bold")

    for i, v in enumerate(band_counts.values):
        ax.text(i, v + 0.5, str(v), ha="center", fontweight="bold")

    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(f"{IMAGES_DIR}/13_bradford_factor_distribution.png", dpi=150)
    plt.close(fig)
    print(f"    saved {IMAGES_DIR}/13_bradford_factor_distribution.png")


def plot_cost_by_department(dept_df: pd.DataFrame):
    fig, ax = plt.subplots(figsize=(10, 5.5))
    x = np.arange(len(dept_df))
    width = 0.38

    ax.bar(x - width / 2, dept_df["Total Absence Cost (INR)"], width,
           label="Absence Cost", color="#B23A48")
    ax.bar(x + width / 2, dept_df["Total Overtime Cost (INR)"], width,
           label="Overtime Cost", color="#6C4E9C")

    ax.set_xticks(x)
    ax.set_xticklabels(dept_df["Department"], rotation=30, ha="right")
    ax.set_ylabel("Cost (INR)")
    ax.set_title("Cost of Absenteeism and Overtime by Department (6 Months)",
                 fontweight="bold")
    ax.legend()
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(f"{IMAGES_DIR}/14_cost_of_absenteeism_by_department.png", dpi=150)
    plt.close(fig)
    print(f"    saved {IMAGES_DIR}/14_cost_of_absenteeism_by_department.png")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print("=" * 75)
    print("BUSINESS IMPACT AND COST ANALYSIS")
    print("=" * 75)

    df = pd.read_excel(CLEAN_PATH)
    summary_df = pd.read_excel(SUMMARY_PATH, sheet_name="Employee Summary")

    bradford_df = calculate_bradford_factor(df)
    cost_df = calculate_cost_impact(summary_df)

    merged = cost_df.merge(bradford_df, on="Employee ID", how="left")
    risk_df = calculate_risk_score(merged)

    dept_df = department_cost_summary(risk_df)
    roi_df = intervention_roi(risk_df)

    plot_bradford_distribution(risk_df)
    plot_cost_by_department(dept_df)

    # --- Headline figures for the report ---
    total_cost = risk_df["Total Cost Impact"].sum()
    annualised = risk_df["Annualised Cost Impact"].sum()
    absence_cost = risk_df["Cost of Absenteeism"].sum()
    overtime_cost = risk_df["Overtime Cost"].sum()
    avg_absenteeism = risk_df["Absenteeism Rate %"].mean()
    high_risk = (risk_df["Risk Category"] == "High").sum()
    critical_bradford = (risk_df["Bradford Factor"] >= 125).sum()

    print("\n" + "=" * 75)
    print("HEADLINE BUSINESS FINDINGS")
    print("=" * 75)
    print(f"Average absenteeism rate           : {avg_absenteeism:.2f}%")
    print(f"Cost of absenteeism (6 months)     : INR {absence_cost:,.0f}")
    print(f"Overtime cost (6 months)           : INR {overtime_cost:,.0f}")
    print(f"TOTAL cost impact (6 months)       : INR {total_cost:,.0f}")
    print(f"Annualised cost impact             : INR {annualised:,.0f}")
    print(f"Employees at HIGH risk             : {high_risk} of {len(risk_df)}")
    print(f"Employees above Bradford trigger   : {critical_bradford} of {len(risk_df)}")
    print(f"Costliest department               : {dept_df.iloc[0]['Department']} "
          f"(INR {dept_df.iloc[0]['Total Cost Impact (INR)']:,.0f})")

    print("\nINTERVENTION BUSINESS CASE")
    print(roi_df.to_string(index=False))

    # --- Export ---
    employee_cols = [
        "Employee ID", "Employee Name", "Department", "Designation", "Manager",
        "Attendance Percentage", "Absenteeism Rate %", "Days Absent",
        "Absence Spells (S)", "Bradford Factor", "Bradford Band",
        "Average Performance Rating", "Overtime Total",
        "Cost of Absenteeism", "Overtime Cost", "Total Cost Impact",
        "Risk Score", "Risk Category", "Risk Factors", "Recommended Action",
    ]

    watchlist = risk_df[risk_df["Risk Category"] == "High"][employee_cols].sort_values(
        "Risk Score", ascending=False
    )

    with pd.ExcelWriter(OUTPUT_PATH, engine="openpyxl") as writer:
        roi_df.to_excel(writer, index=False, sheet_name="Executive Business Case")
        dept_df.to_excel(writer, index=False, sheet_name="Department Cost Summary")
        risk_df[employee_cols].sort_values("Risk Score", ascending=False).to_excel(
            writer, index=False, sheet_name="Employee Risk Register")
        watchlist.to_excel(writer, index=False, sheet_name="HR Watchlist (High Risk)")
        bradford_df.sort_values("Bradford Factor", ascending=False).to_excel(
            writer, index=False, sheet_name="Bradford Factor Detail")

    print(f"\nBusiness impact analysis saved to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
