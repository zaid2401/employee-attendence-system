"""
Simulated attendance data generation, for demonstration and testing.

This module exists so the system can be demonstrated without a real HR
export. Generated data is always labelled as simulated when it is stored,
so it can never be mistaken for a genuine workforce record.

Two design decisions make the output behave like real attendance data
rather than noise:

**Absence occurs in multi-day spells.** Illness runs for several days and
earned leave is taken in planned blocks. Independent daily draws would
produce scattered single-day absences, which makes the Bradford Factor
meaningless -- an earlier version of this generator did exactly that and
put half the workforce above the formal-warning threshold.

**A latent engagement factor drives attendance, punctuality and
performance together.** The engagement literature (Harter, Schmidt &
Hayes, 2002) finds engagement relates to several outcomes at once. Drawing
each independently would fix the attendance-performance correlation at
zero by construction, making any test of it circular.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pandas as pd

DEPARTMENTS: dict[str, list[str]] = {
    "Human Resources": ["HR Executive", "HR Manager", "Recruiter"],
    "Finance": ["Accountant", "Finance Analyst", "Finance Manager"],
    "IT": ["Software Engineer", "Senior Software Engineer", "IT Manager", "QA Engineer"],
    "Sales": ["Sales Executive", "Sales Manager", "Business Development Executive"],
    "Marketing": ["Marketing Executive", "Marketing Manager", "Content Strategist"],
    "Operations": ["Operations Executive", "Operations Manager", "Logistics Coordinator"],
    "Customer Support": ["Support Executive", "Support Team Lead"],
}

LEAVE_TYPES = ["Sick Leave", "Casual Leave", "Earned Leave", "Unpaid Leave"]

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

# Typical duration, in working days, of each kind of non-attendance.
SPELL_LENGTHS: dict[str, tuple[int, int]] = {
    "Sick Leave": (1, 3),
    "Casual Leave": (1, 2),
    "Earned Leave": (3, 7),
    "Unpaid Leave": (1, 3),
    "Absent": (1, 2),
}

# Multiplier on the chance of starting an absence spell, by calendar month.
# Loosely reflects the Indian corporate year: monsoon illness mid-year,
# festival leave in the autumn, and a push to attend at financial year end.
SEASONAL_ABSENCE_FACTOR: dict[int, float] = {
    1: 0.95,   # January  - post-holiday return, steady
    2: 0.90,   # February - steady
    3: 0.80,   # March    - financial year end, attendance pushed up
    4: 1.00,   # April    - new financial year
    5: 1.10,   # May      - summer
    6: 1.25,   # June     - monsoon onset, illness rises
    7: 1.30,   # July     - monsoon peak
    8: 1.20,   # August   - monsoon
    9: 1.15,   # September
    10: 1.25,  # October  - festival season, planned leave
    11: 1.20,  # November - festival season
    12: 1.10,  # December - year end holidays
}

COLUMN_ORDER = [
    "Employee ID", "Employee Name", "Department", "Designation", "Date",
    "Attendance Status", "Working Hours", "Late Arrival", "Overtime Hours",
    "Leave Type", "Performance Rating", "Salary", "Manager",
]


@dataclass
class GeneratorSettings:
    """Parameters for a generation run."""

    num_employees: int = 120
    start_date: date = date(2026, 1, 1)
    end_date: date = date(2026, 6, 30)
    seed: int = 42
    inject_quality_issues: bool = True
    apply_seasonality: bool = True

    def validate(self) -> list[str]:
        problems = []
        if not 1 <= self.num_employees <= 5000:
            problems.append("Number of employees must be between 1 and 5,000.")
        if self.start_date >= self.end_date:
            problems.append("Start date must be before the end date.")
        if (self.end_date - self.start_date).days > 366 * 3:
            problems.append("Period cannot exceed three years.")
        return problems

    @property
    def working_days(self) -> pd.DatetimeIndex:
        return pd.bdate_range(self.start_date, self.end_date)


# ----------------------------------------------------------------------
# Employee master
# ----------------------------------------------------------------------

def build_employee_master(num_employees: int, seed: int = 42) -> pd.DataFrame:
    """One master row per employee: identity, role, manager and salary.

    Salary is banded by seniority so that the cost model produces a
    realistic spread rather than a uniform figure.
    """
    rng = np.random.default_rng(seed)

    managers = {
        department: f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        for department in DEPARTMENTS
    }

    records = []
    for index in range(1, num_employees + 1):
        department = str(rng.choice(list(DEPARTMENTS.keys())))
        designation = str(rng.choice(DEPARTMENTS[department]))

        if "Manager" in designation or "Lead" in designation:
            salary = rng.integers(75_000, 120_000)
        elif "Senior" in designation:
            salary = rng.integers(60_000, 90_000)
        else:
            salary = rng.integers(35_000, 65_000)

        records.append({
            "Employee ID": f"EMP{index:04d}",
            "Employee Name": f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}",
            "Department": department,
            "Designation": designation,
            "Manager": managers[department],
            "Salary": int(salary),
        })

    return pd.DataFrame(records)


# ----------------------------------------------------------------------
# Attendance records
# ----------------------------------------------------------------------

def generate_attendance(employee_master: pd.DataFrame,
                        settings: GeneratorSettings) -> pd.DataFrame:
    """One row per employee per working day, with spell-based absence."""
    rng = np.random.default_rng(settings.seed + 7)
    working_days = settings.working_days

    rows = []
    for _, employee in employee_master.iterrows():
        # Latent engagement, unobserved in the output but driving three
        # correlated behaviours. Beta(5,3) skews toward the engaged end.
        engagement = rng.beta(5, 3)

        # Probability of NOT starting an absence spell on a given day.
        # Because each spell then runs ~2.1 days, realised attendance lands
        # materially lower -- calibrated to roughly 86-97%, which brackets
        # the 90-95% norm for Indian corporate workforces.
        base_present_prob = 0.93 + 0.06 * np.clip(engagement + rng.normal(0, 0.18), 0, 1)
        late_prob = float(np.clip(0.32 - 0.24 * engagement + rng.normal(0, 0.05), 0.02, 0.38))
        performance_baseline = float(np.clip(2.3 + 2.3 * engagement + rng.normal(0, 0.5), 1.5, 5.0))

        spell_remaining = 0
        spell_status: str | None = None
        spell_leave_type = "Not Applicable"

        for day in working_days:
            if spell_remaining > 0:
                status = spell_status
                leave_type_today = spell_leave_type
                spell_remaining -= 1
            else:
                # Seasonality raises or lowers the chance of a spell starting
                factor = (SEASONAL_ABSENCE_FACTOR.get(day.month, 1.0)
                          if settings.apply_seasonality else 1.0)
                absence_chance = min((1 - base_present_prob) * factor, 0.5)
                present_prob = 1 - absence_chance

                roll = rng.random()
                if roll < present_prob:
                    status = "Present"
                    leave_type_today = "Not Applicable"
                else:
                    if roll < present_prob + absence_chance * 0.55:
                        status = "Leave"
                        leave_type_today = str(
                            rng.choice(LEAVE_TYPES, p=[0.35, 0.35, 0.25, 0.05])
                        )
                        low, high = SPELL_LENGTHS[leave_type_today]
                    else:
                        status = "Absent"
                        leave_type_today = "Not Applicable"
                        low, high = SPELL_LENGTHS["Absent"]

                    # The current day is the first of the spell, hence the -1
                    spell_remaining = int(rng.integers(low, high + 1)) - 1
                    spell_status = status
                    spell_leave_type = leave_type_today

            if status == "Present":
                late_arrival = "Yes" if rng.random() < late_prob else "No"
                hours = round(float(np.clip(rng.normal(8.3, 1.0), 4, 12)), 1)
                overtime = round(max(0.0, float(rng.normal(0.6, 1.0))), 1) if hours > 8 else 0.0
                performance = performance_baseline - (0.4 if late_arrival == "Yes" else 0.0)
            else:
                late_arrival = "No"
                hours = 0.0
                overtime = 0.0
                performance = np.nan

            rows.append({
                "Employee ID": employee["Employee ID"],
                "Employee Name": employee["Employee Name"],
                "Department": employee["Department"],
                "Designation": employee["Designation"],
                "Date": day,
                "Attendance Status": status,
                "Working Hours": hours,
                "Late Arrival": late_arrival,
                "Overtime Hours": overtime,
                "Leave Type": leave_type_today,
                "Performance Rating": (
                    int(np.clip(round(performance), 1, 5))
                    if not np.isnan(performance) else np.nan
                ),
                "Salary": employee["Salary"],
                "Manager": employee["Manager"],
            })

    return pd.DataFrame(rows)


def inject_quality_issues(df: pd.DataFrame, seed: int = 99) -> pd.DataFrame:
    """Adds realistic export defects: missing values and duplicate rows.

    Real biometric exports are never clean. Including these defects means
    the validation and cleaning stages have genuine work to do, and lets a
    demonstration show them actually catching something.
    """
    rng = np.random.default_rng(seed)
    df = df.copy()

    present_index = df[df["Attendance Status"] == "Present"].index
    if len(present_index) > 0:
        # ~1.5% missing working hours (biometric log failure)
        missing_hours = rng.choice(
            present_index, size=max(1, int(len(present_index) * 0.015)), replace=False)
        df.loc[missing_hours, "Working Hours"] = np.nan

        # ~1% missing performance rating
        missing_perf = rng.choice(
            present_index, size=max(1, int(len(present_index) * 0.01)), replace=False)
        df.loc[missing_perf, "Performance Rating"] = np.nan

    # ~0.5% duplicated rows (double export / re-punch)
    if len(df) > 200:
        duplicates = df.sample(frac=0.005, random_state=seed)
        df = pd.concat([df, duplicates], ignore_index=True)

    return df


def generate(settings: GeneratorSettings | None = None) -> pd.DataFrame:
    """Produces a complete raw attendance dataset."""
    settings = settings or GeneratorSettings()

    problems = settings.validate()
    if problems:
        raise ValueError("; ".join(problems))

    master = build_employee_master(settings.num_employees, settings.seed)
    df = generate_attendance(master, settings)

    if settings.inject_quality_issues:
        df = inject_quality_issues(df, settings.seed + 99)

    # Shuffle so the file does not look artificially sorted by employee
    df = df.sample(frac=1, random_state=settings.seed + 1).reset_index(drop=True)
    return df[COLUMN_ORDER]


# ----------------------------------------------------------------------
# Monthly segregation
# ----------------------------------------------------------------------

def split_by_month(df: pd.DataFrame) -> list[tuple[str, str, pd.DataFrame]]:
    """Splits a dataset into one frame per calendar month.

    Returns a list of (period_key, display_label, frame) ordered
    chronologically -- for example ("2026-01", "January 2026", frame).

    Monthly segregation is how a real HR department actually receives
    attendance data: one export at the end of each payroll cycle, not one
    file covering half a year. Storing each month as its own dataset makes
    the upload history meaningful and lets month-on-month comparison be
    demonstrated.
    """
    if df.empty:
        return []

    frame = df.copy()
    frame["Date"] = pd.to_datetime(frame["Date"], errors="coerce")
    frame = frame.dropna(subset=["Date"])

    periods = frame["Date"].dt.to_period("M")
    chunks = []

    for period in sorted(periods.unique()):
        month_frame = frame[periods == period].copy()
        if month_frame.empty:
            continue
        label = pd.Timestamp(period.start_time).strftime("%B %Y")
        chunks.append((str(period), label, month_frame.reset_index(drop=True)))

    return chunks


def monthly_overview(df: pd.DataFrame) -> pd.DataFrame:
    """A per-month summary of what was generated, for display before saving."""
    chunks = split_by_month(df)
    if not chunks:
        return pd.DataFrame(columns=["Month", "Records", "Employees", "Working days"])

    return pd.DataFrame([
        {
            "Month": label,
            "Records": f"{len(frame):,}",
            "Employees": frame["Employee ID"].nunique(),
            "Working days": frame["Date"].dt.normalize().nunique(),
        }
        for _, label, frame in chunks
    ])
