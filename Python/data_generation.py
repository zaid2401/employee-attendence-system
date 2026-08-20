"""
Employee Attendance Analysis and Performance Monitoring System
----------------------------------------------------------------
Script: data_generation.py

Purpose:
    Generates a realistic synthetic employee attendance dataset for the
    HR Analytics capstone project. The dataset simulates one quarter of
    daily attendance records across a mid-sized company.

Output:
    ../Dataset/raw_attendance_data.xlsx

Run:
    python data_generation.py
"""

import numpy as np
import pandas as pd
from datetime import timedelta

# Reproducibility: fixed seed so the dataset is the same on every run
np.random.seed(42)

# ---------------------------------------------------------------------------
# 1. Reference (master) data
# ---------------------------------------------------------------------------

DEPARTMENTS = {
    "Human Resources": ["HR Executive", "HR Manager", "Recruiter"],
    "Finance": ["Accountant", "Finance Analyst", "Finance Manager"],
    "IT": ["Software Engineer", "Senior Software Engineer", "IT Manager", "QA Engineer"],
    "Sales": ["Sales Executive", "Sales Manager", "Business Development Executive"],
    "Marketing": ["Marketing Executive", "Marketing Manager", "Content Strategist"],
    "Operations": ["Operations Executive", "Operations Manager", "Logistics Coordinator"],
    "Customer Support": ["Support Executive", "Support Team Lead"],
}

LEAVE_TYPES = ["Sick Leave", "Casual Leave", "Earned Leave", "Unpaid Leave", "Not Applicable"]

NUM_EMPLOYEES = 120          # unique headcount
START_DATE = pd.Timestamp("2026-01-01")
END_DATE = pd.Timestamp("2026-06-30")   # 6 months of working days -> 1000+ records

FIRST_NAMES = [
    "Aarav", "Vivaan", "Aditya", "Vihaan", "Arjun", "Sai", "Reyansh", "Krishna",
    "Ishaan", "Rohan", "Ananya", "Diya", "Isha", "Kavya", "Meera", "Priya",
    "Riya", "Saanvi", "Tanya", "Zara", "Aryan", "Kabir", "Yash", "Neha",
    "Pooja", "Sanya", "Aditi", "Karan", "Manav", "Nisha", "Om", "Pranav",
    "Rahul", "Simran", "Tara", "Uday", "Varun", "Wafa", "Yamini", "Zoya",
]
LAST_NAMES = [
    "Sharma", "Verma", "Gupta", "Iyer", "Nair", "Reddy", "Rao", "Mehta",
    "Kapoor", "Malhotra", "Chatterjee", "Bose", "Desai", "Joshi", "Kulkarni",
    "Pillai", "Menon", "Agarwal", "Bhatt", "Chauhan",
]


def build_employee_master(num_employees: int) -> pd.DataFrame:
    """Creates one master row per unique employee (ID, name, dept, role, manager, salary)."""
    rng = np.random.default_rng(42)
    records = []

    # Pre-assign a pool of managers per department (senior-most designation)
    dept_managers = {}
    for dept, designations in DEPARTMENTS.items():
        manager_name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        dept_managers[dept] = manager_name

    for i in range(1, num_employees + 1):
        emp_id = f"EMP{i:04d}"
        name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        dept = rng.choice(list(DEPARTMENTS.keys()))
        designation = rng.choice(DEPARTMENTS[dept])
        manager = dept_managers[dept]

        # Base salary depends on designation seniority (simple realistic banding)
        if "Manager" in designation or "Lead" in designation:
            base_salary = rng.integers(75000, 120000)
        elif "Senior" in designation:
            base_salary = rng.integers(60000, 90000)
        else:
            base_salary = rng.integers(35000, 65000)

        records.append({
            "Employee ID": emp_id,
            "Employee Name": name,
            "Department": dept,
            "Designation": designation,
            "Manager": manager,
            "Salary": int(base_salary),
        })

    return pd.DataFrame(records)


# Typical duration (in working days) of each kind of non-attendance.
# Real absence is not a series of independent daily coin-flips: illness runs
# for several days, and earned leave is normally taken as a planned block.
# Modelling these as SPELLS is what makes the Bradford Factor meaningful.
SPELL_LENGTHS = {
    "Sick Leave": (1, 3),
    "Casual Leave": (1, 2),
    "Earned Leave": (3, 7),
    "Unpaid Leave": (1, 3),
    "Absent": (1, 2),
}


def generate_attendance_records(employee_master: pd.DataFrame,
                                 start_date: pd.Timestamp,
                                 end_date: pd.Timestamp) -> pd.DataFrame:
    """Creates one row per employee per working day (Mon-Fri), with attendance behaviour.

    Non-attendance is generated as multi-day spells rather than independent
    daily draws, so that absence clusters the way it does in a real workforce.
    """
    rng = np.random.default_rng(7)
    working_days = pd.bdate_range(start_date, end_date)  # business days only

    rows = []
    for _, emp in employee_master.iterrows():
        # Latent "employee engagement" factor, unobserved in the final dataset.
        # The engagement literature (Harter, Schmidt & Hayes, 2002) finds that
        # engagement drives attendance, punctuality AND performance. Modelling
        # them as sharing this common cause -- rather than drawing each
        # independently -- is what allows the relationship between attendance
        # and performance to be a genuine research question rather than one
        # whose answer is fixed at zero by the construction of the simulation.
        # Each outcome gets its own independent noise term, so the relationship
        # is real but far from deterministic, as in an actual workforce.
        engagement = rng.beta(5, 3)  # skewed toward the engaged end, as in most firms

        # Probability of NOT starting an absence spell on a given day. Because
        # each spell then runs ~2.1 days on average, realised attendance lands
        # materially lower -- calibrated here to roughly 86-97%, which brackets
        # the 90-95% norm reported for Indian corporate workforces.
        present_prob = 0.93 + 0.06 * np.clip(engagement + rng.normal(0, 0.18), 0, 1)

        # More engaged employees arrive late less often
        late_prob = float(np.clip(0.32 - 0.24 * engagement + rng.normal(0, 0.05), 0.02, 0.38))

        performance_baseline = float(
            np.clip(2.3 + 2.3 * engagement + rng.normal(0, 0.5), 1.5, 5.0)
        )

        # Tracks an in-progress absence/leave spell across consecutive days
        spell_days_remaining = 0
        spell_status = None
        spell_leave_type = "Not Applicable"

        for day in working_days:
            if spell_days_remaining > 0:
                # Continue the spell already under way
                status = spell_status
                leave_type_for_day = spell_leave_type
                spell_days_remaining -= 1
            else:
                status_roll = rng.random()
                if status_roll < present_prob:
                    status = "Present"
                    leave_type_for_day = "Not Applicable"
                else:
                    # A non-attendance event begins: decide its type, then its length
                    if status_roll < present_prob + (1 - present_prob) * 0.55:
                        status = "Leave"
                        leave_type_for_day = rng.choice(
                            LEAVE_TYPES[:4], p=[0.35, 0.35, 0.25, 0.05]
                        )
                        low, high = SPELL_LENGTHS[leave_type_for_day]
                    else:
                        status = "Absent"
                        leave_type_for_day = "Not Applicable"
                        low, high = SPELL_LENGTHS["Absent"]

                    # The current day is the first of the spell, hence the -1
                    spell_days_remaining = int(rng.integers(low, high + 1)) - 1
                    spell_status = status
                    spell_leave_type = leave_type_for_day

            if status == "Present":
                late_arrival = "Yes" if rng.random() < late_prob else "No"
                working_hours = round(np.clip(rng.normal(8.3, 1.0), 4, 12), 1)
                overtime_hours = round(max(0, rng.normal(0.6, 1.0)), 1) if working_hours > 8 else 0.0
                leave_type = "Not Applicable"
                # Performance dips slightly on late-arrival days
                perf = performance_baseline - (0.4 if late_arrival == "Yes" else 0)
            elif status == "Leave":
                late_arrival = "No"
                working_hours = 0.0
                overtime_hours = 0.0
                leave_type = leave_type_for_day
                perf = np.nan
            else:  # Absent
                late_arrival = "No"
                working_hours = 0.0
                overtime_hours = 0.0
                leave_type = "Not Applicable"
                perf = np.nan

            performance_rating = (
                int(np.clip(round(perf), 1, 5)) if not np.isnan(perf) else np.nan
            )

            rows.append({
                "Employee ID": emp["Employee ID"],
                "Employee Name": emp["Employee Name"],
                "Department": emp["Department"],
                "Designation": emp["Designation"],
                "Date": day,
                "Attendance Status": status,
                "Working Hours": working_hours,
                "Late Arrival": late_arrival,
                "Overtime Hours": overtime_hours,
                "Leave Type": leave_type,
                "Performance Rating": performance_rating,
                "Salary": emp["Salary"],
                "Manager": emp["Manager"],
            })

    return pd.DataFrame(rows)


def inject_data_quality_issues(df: pd.DataFrame) -> pd.DataFrame:
    """Deliberately introduces a small % of missing values and duplicate rows.

    This mimics real-world messy HR exports so the cleaning script
    (data_cleaning.py) has genuine work to do -- a key rubric point for
    the capstone's 'Python Data Cleaning' section.
    """
    rng = np.random.default_rng(99)
    df = df.copy()

    # ~1.5% missing Working Hours on Present days (e.g. biometric log failure)
    present_idx = df[df["Attendance Status"] == "Present"].index
    missing_hours_idx = rng.choice(present_idx, size=int(len(present_idx) * 0.015), replace=False)
    df.loc[missing_hours_idx, "Working Hours"] = np.nan

    # ~1% missing Performance Rating on Present days
    missing_perf_idx = rng.choice(present_idx, size=int(len(present_idx) * 0.01), replace=False)
    df.loc[missing_perf_idx, "Performance Rating"] = np.nan

    # Duplicate ~0.5% of rows (simulates double export / re-punch entries)
    dup_rows = df.sample(frac=0.005, random_state=99)
    df = pd.concat([df, dup_rows], ignore_index=True)

    return df


def main():
    print("Building employee master list...")
    employee_master = build_employee_master(NUM_EMPLOYEES)

    print("Generating daily attendance records...")
    attendance_df = generate_attendance_records(employee_master, START_DATE, END_DATE)

    print("Injecting realistic data quality issues (missing values, duplicates)...")
    attendance_df = inject_data_quality_issues(attendance_df)

    # Shuffle rows so it doesn't look artificially sorted by employee
    attendance_df = attendance_df.sample(frac=1, random_state=1).reset_index(drop=True)

    # Reorder columns to match the project specification
    column_order = [
        "Employee ID", "Employee Name", "Department", "Designation", "Date",
        "Attendance Status", "Working Hours", "Late Arrival", "Overtime Hours",
        "Leave Type", "Performance Rating", "Salary", "Manager",
    ]
    attendance_df = attendance_df[column_order]

    output_path = "../Dataset/raw_attendance_data.xlsx"
    attendance_df.to_excel(output_path, index=False, sheet_name="Attendance")

    print(f"\nDone. {len(attendance_df):,} records generated for {NUM_EMPLOYEES} employees.")
    print(f"Saved to: {output_path}")


if __name__ == "__main__":
    main()
