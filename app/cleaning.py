"""
Cleaning, repair and feature engineering.

Where validation reports problems, this module fixes them. It is written
as pure functions over DataFrames -- no file paths, no printing -- so the
same code serves the command-line pipeline and the web upload.

The imputation policy is deliberate: missing values are never filled with
a single global default. Each column gets a rule that reflects what the
absence actually means. A blank working-hours field on a present day is a
recording failure and is imputed; the same blank on an absent day is a
structural zero; a blank performance rating on an absent day is genuinely
not applicable and is left null, because filling it would fabricate data.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import schema

TEXT_DEFAULTS = {
    "Employee Name": "Unknown",
    "Department": "Unknown",
    "Designation": "Unknown",
    "Manager": "Unknown",
    "Leave Type": "Not Applicable",
}


@dataclass
class CleaningReport:
    """What the cleaning stage actually did, for display and audit."""

    rows_in: int = 0
    rows_out: int = 0
    duplicates_removed: int = 0
    invalid_dates_dropped: int = 0
    invalid_status_dropped: int = 0
    blank_ids_dropped: int = 0
    hours_imputed: int = 0
    performance_imputed: int = 0
    columns_added: list = field(default_factory=list)
    values_clipped: int = 0

    @property
    def rows_dropped(self) -> int:
        return self.rows_in - self.rows_out

    def to_frame(self) -> pd.DataFrame:
        rows = [
            ("Rows received", f"{self.rows_in:,}"),
            ("Duplicate employee/date records removed", f"{self.duplicates_removed:,}"),
            ("Rows dropped - unreadable date", f"{self.invalid_dates_dropped:,}"),
            ("Rows dropped - invalid attendance status", f"{self.invalid_status_dropped:,}"),
            ("Rows dropped - blank employee ID", f"{self.blank_ids_dropped:,}"),
            ("Working hours imputed (employee median)", f"{self.hours_imputed:,}"),
            ("Performance ratings imputed (employee median)", f"{self.performance_imputed:,}"),
            ("Out-of-range values clipped", f"{self.values_clipped:,}"),
            ("Missing columns created with defaults",
             ", ".join(self.columns_added) if self.columns_added else "None"),
            ("Rows available for analysis", f"{self.rows_out:,}"),
        ]
        return pd.DataFrame(rows, columns=["Step", "Result"])


# ----------------------------------------------------------------------
# Individual stages
# ----------------------------------------------------------------------

def ensure_columns(df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
    """Creates any absent optional columns so downstream code can assume they exist.

    This is what allows a minimal three-column upload to flow through the
    same pipeline as a complete export.
    """
    df = df.copy()

    for column in schema.COLUMN_NAMES:
        if column in df.columns:
            continue
        report.columns_added.append(column)

        if column in TEXT_DEFAULTS:
            df[column] = TEXT_DEFAULTS[column]
        elif column == "Late Arrival":
            df[column] = "No"
        elif column in ("Working Hours", "Overtime Hours"):
            df[column] = np.nan
        elif column in ("Performance Rating", "Salary"):
            df[column] = np.nan
        else:
            df[column] = np.nan

    return df


def normalise_values(df: pd.DataFrame) -> pd.DataFrame:
    """Maps status and late-arrival spellings onto their canonical values."""
    df = df.copy()
    df["Attendance Status"] = schema.normalise_status(df["Attendance Status"])
    df["Late Arrival"] = schema.normalise_late(df["Late Arrival"])
    return df


def drop_blank_ids(df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
    before = len(df)
    df = df[df["Employee ID"].notna()].copy()
    df["Employee ID"] = df["Employee ID"].astype(str).str.strip()
    df = df[df["Employee ID"] != ""]
    report.blank_ids_dropped = before - len(df)
    return df


def convert_dates(df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
    """Parses dates and derives the period columns used for trend analysis."""
    df = df.copy()
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")

    before = len(df)
    df = df.dropna(subset=["Date"])
    report.invalid_dates_dropped = before - len(df)

    df["Month"] = df["Date"].dt.to_period("M").astype(str)
    df["Month Name"] = df["Date"].dt.strftime("%B %Y")
    df["Weekday"] = df["Date"].dt.day_name()
    return df


def remove_duplicates(df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
    """An employee cannot hold two attendance statuses on the same date."""
    before = len(df)
    df = df.drop_duplicates(subset=["Employee ID", "Date"], keep="first").copy()
    report.duplicates_removed = before - len(df)
    return df


def validate_categories(df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
    """Drops rows whose status is outside the permitted domain."""
    before = len(df)
    df = df[df["Attendance Status"].isin(schema.VALID_STATUSES)].copy()
    report.invalid_status_dropped = before - len(df)

    df.loc[~df["Late Arrival"].isin(schema.VALID_LATE), "Late Arrival"] = "No"
    return df


def coerce_numerics(df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
    """Forces numeric columns to numbers and clips impossible values."""
    df = df.copy()
    clipped = 0

    for column, low, high in (("Working Hours", 0, 24), ("Overtime Hours", 0, 24)):
        values = pd.to_numeric(df[column], errors="coerce")
        out_of_range = ((values < low) | (values > high)) & values.notna()
        clipped += int(out_of_range.sum())
        df[column] = values.clip(low, high)

    performance = pd.to_numeric(df["Performance Rating"], errors="coerce")
    df["Performance Rating"] = performance

    salary = pd.to_numeric(df["Salary"], errors="coerce")
    negative = (salary < 0) & salary.notna()
    clipped += int(negative.sum())
    df["Salary"] = salary.mask(negative, np.nan)

    report.values_clipped = clipped
    return df


def handle_missing(df: pd.DataFrame, report: CleaningReport) -> pd.DataFrame:
    """Per-column imputation. See the module docstring for the reasoning."""
    df = df.copy()
    present = df["Attendance Status"] == "Present"

    # Working hours on a present day: the employee's own median preserves
    # their individual pattern rather than pulling them to a company mean.
    missing_hours = present & df["Working Hours"].isna()
    report.hours_imputed = int(missing_hours.sum())
    if present.any():
        median_hours = df[present].groupby("Employee ID")["Working Hours"].transform("median")
        df.loc[present, "Working Hours"] = df.loc[present, "Working Hours"].fillna(median_hours)
        # An employee with no recorded hours at all falls back to the company median
        df.loc[present, "Working Hours"] = df.loc[present, "Working Hours"].fillna(
            df.loc[present, "Working Hours"].median()
        )

    # Non-present days are structurally zero, not missing.
    df.loc[~present, "Working Hours"] = 0.0
    df["Working Hours"] = df["Working Hours"].fillna(0.0)
    df["Overtime Hours"] = df["Overtime Hours"].fillna(0.0)
    df.loc[~present, "Overtime Hours"] = df.loc[~present, "Overtime Hours"].fillna(0.0)

    # Performance applies only on present days.
    missing_perf = present & df["Performance Rating"].isna()
    report.performance_imputed = int(missing_perf.sum())
    if present.any():
        median_perf = df[present].groupby("Employee ID")["Performance Rating"].transform("median")
        df.loc[present, "Performance Rating"] = (
            df.loc[present, "Performance Rating"].fillna(median_perf)
        )
    df["Performance Rating"] = df["Performance Rating"].round(0)
    # Left deliberately null on absent/leave days -- not applicable, not missing.
    df.loc[~present, "Performance Rating"] = np.nan

    # Salary is an employee attribute, so a gap can be filled from their own records.
    df["Salary"] = df.groupby("Employee ID")["Salary"].transform(lambda s: s.ffill().bfill())

    df["Leave Type"] = df["Leave Type"].fillna("Not Applicable")
    df.loc[df["Attendance Status"] != "Leave", "Leave Type"] = "Not Applicable"

    for column, default in TEXT_DEFAULTS.items():
        if column != "Leave Type":
            df[column] = df[column].fillna(default).astype(str).replace("nan", default)

    return df


def add_flags(df: pd.DataFrame) -> pd.DataFrame:
    """Binary indicator columns, which make every later aggregation a simple sum."""
    df = df.copy()
    df["Is Present"] = (df["Attendance Status"] == "Present").astype(int)
    df["Is Absent"] = (df["Attendance Status"] == "Absent").astype(int)
    df["Is Leave"] = (df["Attendance Status"] == "Leave").astype(int)
    df["Is Late"] = (df["Late Arrival"] == "Yes").astype(int)
    return df


# ----------------------------------------------------------------------
# Orchestration
# ----------------------------------------------------------------------

def clean(df: pd.DataFrame) -> tuple[pd.DataFrame, CleaningReport]:
    """Runs the full cleaning pipeline over a validated raw frame."""
    report = CleaningReport(rows_in=len(df))

    df, _ = schema.normalise_headers(df)
    df = ensure_columns(df, report)
    df = drop_blank_ids(df, report)
    df = normalise_values(df)
    df = convert_dates(df, report)
    df = remove_duplicates(df, report)
    df = validate_categories(df, report)
    df = coerce_numerics(df, report)
    df = handle_missing(df, report)
    df = add_flags(df)

    df = df.sort_values(["Employee ID", "Date"]).reset_index(drop=True)
    report.rows_out = len(df)
    return df, report
