"""
Validation of an uploaded attendance file.

The difference between a demonstration and a production system is what
happens when the input is wrong. A demo crashes with a stack trace. A
production system tells the user which column is missing, how many rows
are affected, and what to do about it.

Nothing here modifies data. Validation reports; cleaning repairs.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from . import schema


@dataclass
class Issue:
    """A single validation finding."""
    severity: str           # "error" | "warning" | "info"
    message: str
    detail: str = ""
    affected_rows: int = 0


@dataclass
class ValidationReport:
    """The outcome of validating a file, in a form the UI can render directly."""

    issues: list[Issue] = field(default_factory=list)
    row_count: int = 0
    column_count: int = 0
    renamed_headers: dict = field(default_factory=dict)
    detected_columns: list = field(default_factory=list)
    missing_required: list = field(default_factory=list)
    missing_optional: list = field(default_factory=list)
    can_cost: bool = True

    # ------------------------------------------------------------------

    def add(self, severity: str, message: str, detail: str = "", rows: int = 0) -> None:
        self.issues.append(Issue(severity, message, detail, rows))

    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "warning"]

    @property
    def infos(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == "info"]

    @property
    def is_valid(self) -> bool:
        """A file is usable when it has no errors. Warnings are repairable."""
        return not self.errors and self.row_count > 0

    def to_frame(self) -> pd.DataFrame:
        order = {"error": 0, "warning": 1, "info": 2}
        rows = sorted(self.issues, key=lambda i: order.get(i.severity, 3))
        return pd.DataFrame([
            {
                "Severity": i.severity.capitalize(),
                "Issue": i.message,
                "Rows affected": i.affected_rows or "-",
                "Detail": i.detail,
            }
            for i in rows
        ])

    def summary_line(self) -> str:
        if not self.is_valid:
            return f"File rejected - {len(self.errors)} error(s) must be fixed."
        if self.warnings:
            return (f"File accepted with {len(self.warnings)} warning(s). "
                    f"{self.row_count:,} rows ready to process.")
        return f"File validated successfully. {self.row_count:,} rows ready to process."


# ----------------------------------------------------------------------
# Reading
# ----------------------------------------------------------------------

def read_any(source, filename: str = "") -> pd.DataFrame:
    """Reads an uploaded file into a DataFrame, choosing the parser by extension.

    `source` may be a path, a file-like object, or raw bytes -- which is
    what Streamlit's uploader provides.
    """
    name = (filename or getattr(source, "name", "") or str(source)).lower()

    if isinstance(source, (bytes, bytearray)):
        source = io.BytesIO(source)

    if name.endswith((".xlsx", ".xlsm", ".xls")):
        return pd.read_excel(source)
    if name.endswith(".csv"):
        return pd.read_csv(source)
    if name.endswith(".tsv") or name.endswith(".txt"):
        return pd.read_csv(source, sep="\t")

    # Unknown extension: try Excel, then fall back to CSV, so an
    # unlabelled export is not rejected outright.
    try:
        return pd.read_excel(source)
    except Exception:
        if hasattr(source, "seek"):
            source.seek(0)
        return pd.read_csv(source)


# ----------------------------------------------------------------------
# Validation
# ----------------------------------------------------------------------

def validate(df: pd.DataFrame) -> tuple[pd.DataFrame, ValidationReport]:
    """Checks a raw frame against the column contract.

    Returns the header-normalised frame alongside the report. The frame is
    returned because header normalisation must happen before validation can
    judge which columns are present, and the caller needs the same frame
    that was judged.
    """
    report = ValidationReport()

    if df is None or df.empty:
        report.add("error", "The file contains no data rows.",
                   "Check that the sheet is not empty and headers are on the first row.")
        return df, report

    df, renames = schema.normalise_headers(df)
    report.renamed_headers = renames
    report.row_count = len(df)
    report.column_count = len(df.columns)
    report.detected_columns = list(df.columns)

    if renames:
        report.add("info", f"{len(renames)} column header(s) matched automatically.",
                   "; ".join(f"'{k}' read as '{v}'" for k, v in renames.items()))

    # --- Required columns ---
    missing_required = [c for c in schema.REQUIRED_COLUMNS if c not in df.columns]
    report.missing_required = missing_required
    if missing_required:
        report.add(
            "error",
            f"Missing required column(s): {', '.join(missing_required)}.",
            "Download the template to see the expected format. "
            "Header spelling is matched loosely, so check the column exists at all.",
        )
        # Without the required columns further checks are meaningless
        return df, report

    # --- Optional columns ---
    missing_optional = [c for c in schema.OPTIONAL_COLUMNS if c not in df.columns]
    report.missing_optional = missing_optional
    if missing_optional:
        report.add("warning",
                   f"{len(missing_optional)} optional column(s) absent.",
                   f"{', '.join(missing_optional)}. These will be filled with safe defaults.")

    # --- Costing feasibility ---
    report.can_cost = all(c in df.columns for c in schema.COST_COLUMNS)
    if not report.can_cost:
        report.add("warning",
                   "No Salary column, so financial impact cannot be calculated.",
                   "Attendance and statistical analysis will still run in full.")

    # --- Dates ---
    parsed_dates = pd.to_datetime(df["Date"], errors="coerce")
    bad_dates = int(parsed_dates.isna().sum())
    if bad_dates == len(df):
        report.add("error", "No values in the Date column could be read as dates.",
                   "Use a standard format such as 2026-01-31 or 31/01/2026.")
    elif bad_dates:
        report.add("warning", "Some dates could not be read and those rows will be dropped.",
                   "Check for text entries or mixed date formats.", bad_dates)

    # --- Attendance status ---
    normalised_status = schema.normalise_status(df["Attendance Status"])
    bad_status = ~normalised_status.isin(schema.VALID_STATUSES) & normalised_status.notna()
    if bad_status.all():
        unexpected = sorted(set(df["Attendance Status"].dropna().astype(str)))[:6]
        report.add("error", "No recognisable values in Attendance Status.",
                   f"Expected Present, Absent or Leave. Found: {', '.join(unexpected)}")
    elif bad_status.any():
        unexpected = sorted(set(df.loc[bad_status, "Attendance Status"].astype(str)))[:6]
        report.add("warning", "Unrecognised Attendance Status values will be dropped.",
                   f"Found: {', '.join(unexpected)}", int(bad_status.sum()))

    # --- Employee identifiers ---
    blank_ids = int(df["Employee ID"].isna().sum())
    if blank_ids:
        report.add("warning", "Rows with a blank Employee ID will be dropped.",
                   "Every attendance record must belong to an identifiable employee.", blank_ids)

    # --- Duplicates ---
    if "Date" in df.columns:
        key = df[["Employee ID", "Date"]].copy()
        key["Date"] = parsed_dates
        duplicates = int(key.duplicated(subset=["Employee ID", "Date"]).sum())
        if duplicates:
            report.add("warning", "Duplicate employee/date records will be de-duplicated.",
                       "An employee cannot hold two attendance statuses on one day; "
                       "the first occurrence is kept.", duplicates)

    # --- Numeric ranges ---
    for column, low, high in (("Working Hours", 0, 24), ("Overtime Hours", 0, 24)):
        if column in df.columns:
            values = pd.to_numeric(df[column], errors="coerce")
            out_of_range = int(((values < low) | (values > high)).sum())
            if out_of_range:
                report.add("warning", f"{column} contains values outside {low}-{high}.",
                           "These will be clipped to the valid range.", out_of_range)

    if "Salary" in df.columns:
        salaries = pd.to_numeric(df["Salary"], errors="coerce")
        negative = int((salaries < 0).sum())
        if negative:
            report.add("warning", "Negative salary values found and will be treated as missing.",
                       "", negative)
        if salaries.notna().any() and salaries.max() > 1_000_000:
            report.add("info", "Large salary values detected.",
                       "If these are annual figures, set Salary basis to 'annual' "
                       "in Settings, or every cost figure will be overstated twelvefold.")

    # --- Coverage ---
    employees = df["Employee ID"].nunique()
    if employees < 5:
        report.add("warning", f"Only {employees} unique employee(s) found.",
                   "Statistical tests need a reasonable sample; results will be unreliable.")

    if parsed_dates.notna().any():
        span_days = (parsed_dates.max() - parsed_dates.min()).days
        if span_days < 20:
            report.add("warning", f"The file covers only {span_days} day(s).",
                       "Monthly trend analysis needs at least a full month.")
        report.add("info", "Period detected.",
                   f"{parsed_dates.min():%d %b %Y} to {parsed_dates.max():%d %b %Y} "
                   f"({employees} employees)")

    return df, report


def validate_file(source, filename: str = "") -> tuple[pd.DataFrame, ValidationReport]:
    """Reads and validates in one step, converting read failures into errors."""
    try:
        df = read_any(source, filename)
    except Exception as exc:                     # noqa: BLE001 - surfaced to the user
        report = ValidationReport()
        report.add("error", "The file could not be opened.", str(exc))
        return pd.DataFrame(), report

    return validate(df)
