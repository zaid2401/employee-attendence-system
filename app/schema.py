"""
The column contract for an attendance file.

This module defines what a valid upload looks like. Keeping it separate
from the validation logic means the contract can be read, documented and
turned into a downloadable template without running any checks.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Column:
    name: str
    dtype: str                  # "text" | "date" | "number" | "integer"
    required: bool
    description: str
    allowed: tuple | None = None
    minimum: float | None = None
    maximum: float | None = None


# Order matters: it is the column order of the generated template.
COLUMNS: tuple[Column, ...] = (
    Column("Employee ID", "text", True,
           "Unique identifier for the employee, e.g. EMP0001"),
    Column("Employee Name", "text", False,
           "Full name. Optional -- 'Unknown' is substituted if absent."),
    Column("Department", "text", True,
           "Functional unit, e.g. Finance"),
    Column("Designation", "text", False,
           "Job title, e.g. Finance Analyst"),
    Column("Date", "date", True,
           "Attendance date. Any recognisable date format."),
    Column("Attendance Status", "text", True,
           "Present, Absent or Leave",
           allowed=("Present", "Absent", "Leave")),
    Column("Working Hours", "number", False,
           "Hours worked that day. 0 or blank on non-present days.",
           minimum=0, maximum=24),
    Column("Late Arrival", "text", False,
           "Yes or No. Treated as No if absent.",
           allowed=("Yes", "No")),
    Column("Overtime Hours", "number", False,
           "Hours beyond the standard shift.",
           minimum=0, maximum=24),
    Column("Leave Type", "text", False,
           "Sick Leave, Casual Leave, Earned Leave, Unpaid Leave, or Not Applicable"),
    Column("Performance Rating", "number", False,
           "Rating on the configured scale. Blank where not applicable.",
           minimum=0, maximum=10),
    Column("Salary", "number", False,
           "Gross salary. Monthly or annual per the Settings page.",
           minimum=0),
    Column("Manager", "text", False,
           "Reporting manager's name."),
)

COLUMN_NAMES: tuple[str, ...] = tuple(c.name for c in COLUMNS)
REQUIRED_COLUMNS: tuple[str, ...] = tuple(c.name for c in COLUMNS if c.required)
OPTIONAL_COLUMNS: tuple[str, ...] = tuple(c.name for c in COLUMNS if not c.required)

VALID_STATUSES = {"Present", "Absent", "Leave"}
VALID_LATE = {"Yes", "No"}

# Columns the cost model needs. Their absence is not fatal -- the rest of
# the analysis still runs -- but the financial figures cannot be produced.
COST_COLUMNS = ("Salary",)

# Common header spellings mapped to the canonical name, so a file that
# says "emp_id" or "Employee Code" still loads instead of being rejected
# for a cosmetic difference.
HEADER_ALIASES: dict[str, str] = {
    "employee id": "Employee ID",
    "employeeid": "Employee ID",
    "emp id": "Employee ID",
    "empid": "Employee ID",
    "emp_id": "Employee ID",
    "employee code": "Employee ID",
    "employee no": "Employee ID",
    "employee number": "Employee ID",
    "employee name": "Employee Name",
    "emp name": "Employee Name",
    "name": "Employee Name",
    "full name": "Employee Name",
    "department": "Department",
    "dept": "Department",
    "designation": "Designation",
    "job title": "Designation",
    "role": "Designation",
    "position": "Designation",
    "date": "Date",
    "attendance date": "Date",
    "work date": "Date",
    "attendance status": "Attendance Status",
    "status": "Attendance Status",
    "attendance": "Attendance Status",
    "working hours": "Working Hours",
    "hours worked": "Working Hours",
    "work hours": "Working Hours",
    "hours": "Working Hours",
    "late arrival": "Late Arrival",
    "late": "Late Arrival",
    "is late": "Late Arrival",
    "overtime hours": "Overtime Hours",
    "overtime": "Overtime Hours",
    "ot hours": "Overtime Hours",
    "ot": "Overtime Hours",
    "leave type": "Leave Type",
    "type of leave": "Leave Type",
    "performance rating": "Performance Rating",
    "performance": "Performance Rating",
    "rating": "Performance Rating",
    "salary": "Salary",
    "gross salary": "Salary",
    "monthly salary": "Salary",
    "ctc": "Salary",
    "manager": "Manager",
    "reporting manager": "Manager",
    "supervisor": "Manager",
}

# Values commonly used for Present/Absent/Leave, normalised to the canonical
# three. Real exports rarely use exactly our wording.
STATUS_ALIASES: dict[str, str] = {
    "p": "Present", "present": "Present", "pres": "Present", "wfh": "Present",
    "work from home": "Present", "on duty": "Present", "1": "Present",
    "a": "Absent", "absent": "Absent", "ab": "Absent", "no show": "Absent", "0": "Absent",
    "l": "Leave", "leave": "Leave", "on leave": "Leave", "lv": "Leave",
    "holiday": "Leave", "vacation": "Leave",
}

LATE_ALIASES: dict[str, str] = {
    "y": "Yes", "yes": "Yes", "true": "Yes", "1": "Yes", "late": "Yes",
    "n": "No", "no": "No", "false": "No", "0": "No", "on time": "No", "ontime": "No",
}


def normalise_headers(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, str]]:
    """Renames recognised header variants to their canonical names.

    Returns the renamed frame and a map of {original: canonical} for the
    ones that were changed, so the UI can show the user what it assumed.
    """
    renames: dict[str, str] = {}
    for original in df.columns:
        key = str(original).strip().lower().replace("_", " ").replace("-", " ")
        key = " ".join(key.split())
        canonical = HEADER_ALIASES.get(key)
        if canonical and canonical != original:
            renames[original] = canonical

    if renames:
        df = df.rename(columns=renames)
    return df, renames


def normalise_status(series: pd.Series) -> pd.Series:
    """Maps common status spellings onto Present / Absent / Leave."""
    def convert(value):
        if pd.isna(value):
            return value
        key = str(value).strip().lower()
        return STATUS_ALIASES.get(key, str(value).strip().title())

    return series.map(convert)


def normalise_late(series: pd.Series) -> pd.Series:
    """Maps common yes/no spellings onto Yes / No."""
    def convert(value):
        if pd.isna(value):
            return "No"
        key = str(value).strip().lower()
        return LATE_ALIASES.get(key, "No")

    return series.map(convert)


def build_template(rows: int = 3) -> pd.DataFrame:
    """Creates an empty template with the correct headers plus example rows.

    Handing users a correctly shaped file is far more effective than
    documenting the format and hoping they match it.
    """
    example = {
        "Employee ID": ["EMP0001", "EMP0001", "EMP0002"],
        "Employee Name": ["Aarav Sharma", "Aarav Sharma", "Diya Nair"],
        "Department": ["Finance", "Finance", "IT"],
        "Designation": ["Finance Analyst", "Finance Analyst", "Software Engineer"],
        "Date": pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-01"]),
        "Attendance Status": ["Present", "Leave", "Present"],
        "Working Hours": [8.5, 0.0, 8.0],
        "Late Arrival": ["No", "No", "Yes"],
        "Overtime Hours": [0.5, 0.0, 0.0],
        "Leave Type": ["Not Applicable", "Sick Leave", "Not Applicable"],
        "Performance Rating": [4, np.nan, 3],
        "Salary": [55000, 55000, 72000],
        "Manager": ["Nisha Pillai", "Nisha Pillai", "Kabir Chauhan"],
    }
    return pd.DataFrame(example).head(rows)[list(COLUMN_NAMES)]


def schema_reference() -> pd.DataFrame:
    """The column contract as a table, for display and documentation."""
    return pd.DataFrame([
        {
            "Column": c.name,
            "Required": "Yes" if c.required else "Optional",
            "Type": c.dtype.capitalize(),
            "Allowed values": ", ".join(c.allowed) if c.allowed else "-",
            "Description": c.description,
        }
        for c in COLUMNS
    ])
