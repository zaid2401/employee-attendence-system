"""
SQLite persistence and upload history.

A script that processes one file and exits is a tool. A system that
remembers what was uploaded, by whom and when -- and lets you compare this
quarter with last -- is an application.

SQLite was chosen over a client/server database because it needs no
installation, no credentials and no running service. The whole store is a
single file that can be backed up by copying it. For a workforce of a few
thousand employees this is entirely adequate; the schema would migrate to
PostgreSQL unchanged if it were not.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import pandas as pd

from .config import DATA_DIR

DB_PATH = DATA_DIR / "attendance.db"

RECORD_COLUMNS = [
    "Employee ID", "Employee Name", "Department", "Designation", "Manager",
    "Date", "Attendance Status", "Working Hours", "Late Arrival",
    "Overtime Hours", "Leave Type", "Performance Rating", "Salary",
    "Month", "Month Name", "Weekday",
    "Is Present", "Is Absent", "Is Leave", "Is Late",
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS datasets (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT    NOT NULL,
    source_filename TEXT,
    uploaded_at     TEXT    NOT NULL,
    row_count       INTEGER NOT NULL,
    employee_count  INTEGER NOT NULL,
    department_count INTEGER,
    period_start    TEXT,
    period_end      TEXT,
    notes           TEXT
);

CREATE TABLE IF NOT EXISTS records (
    dataset_id          INTEGER NOT NULL,
    "Employee ID"       TEXT    NOT NULL,
    "Employee Name"     TEXT,
    "Department"        TEXT,
    "Designation"       TEXT,
    "Manager"           TEXT,
    "Date"              TEXT    NOT NULL,
    "Attendance Status" TEXT,
    "Working Hours"     REAL,
    "Late Arrival"      TEXT,
    "Overtime Hours"    REAL,
    "Leave Type"        TEXT,
    "Performance Rating" REAL,
    "Salary"            REAL,
    "Month"             TEXT,
    "Month Name"        TEXT,
    "Weekday"           TEXT,
    "Is Present"        INTEGER,
    "Is Absent"         INTEGER,
    "Is Leave"          INTEGER,
    "Is Late"           INTEGER,
    FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_records_dataset ON records(dataset_id);
CREATE INDEX IF NOT EXISTS idx_records_employee ON records(dataset_id, "Employee ID");
"""


@contextmanager
def connect(path: Path | None = None):
    """Opens a connection with foreign keys enforced, committing on success."""
    path = Path(path) if path else DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(path: Path | None = None) -> None:
    """Creates the schema if it does not already exist. Safe to call repeatedly."""
    with connect(path) as conn:
        conn.executescript(SCHEMA)


def save_dataset(clean_df: pd.DataFrame, name: str, source_filename: str = "",
                 notes: str = "", path: Path | None = None) -> int:
    """Stores a cleaned dataset and returns its new id."""
    init_db(path)

    period_start = clean_df["Date"].min()
    period_end = clean_df["Date"].max()

    with connect(path) as conn:
        cursor = conn.execute(
            """INSERT INTO datasets
               (name, source_filename, uploaded_at, row_count, employee_count,
                department_count, period_start, period_end, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                name,
                source_filename,
                datetime.now().isoformat(timespec="seconds"),
                len(clean_df),
                int(clean_df["Employee ID"].nunique()),
                int(clean_df["Department"].nunique()),
                period_start.isoformat() if pd.notna(period_start) else None,
                period_end.isoformat() if pd.notna(period_end) else None,
                notes,
            ),
        )
        dataset_id = int(cursor.lastrowid)

        payload = clean_df.reindex(columns=RECORD_COLUMNS).copy()
        payload["Date"] = pd.to_datetime(payload["Date"]).dt.strftime("%Y-%m-%d")
        payload.insert(0, "dataset_id", dataset_id)
        payload.to_sql("records", conn, if_exists="append", index=False)

    return dataset_id


def list_datasets(path: Path | None = None) -> pd.DataFrame:
    """All stored datasets, newest first."""
    init_db(path)
    with connect(path) as conn:
        df = pd.read_sql_query(
            "SELECT * FROM datasets ORDER BY id DESC", conn
        )

    if df.empty:
        return df

    df["uploaded_at"] = pd.to_datetime(df["uploaded_at"], errors="coerce")
    for column in ("period_start", "period_end"):
        df[column] = pd.to_datetime(df[column], errors="coerce")
    return df


def load_dataset(dataset_id: int, path: Path | None = None) -> pd.DataFrame:
    """Reads one stored dataset back as a cleaned DataFrame."""
    init_db(path)
    with connect(path) as conn:
        df = pd.read_sql_query(
            "SELECT * FROM records WHERE dataset_id = ?", conn, params=(dataset_id,)
        )

    if df.empty:
        return df

    df = df.drop(columns=["dataset_id"])
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce")
    # Performance is genuinely null on non-present days; SQLite round-trips
    # that as None, which pandas reads back as NaN. Nothing to repair.
    return df


def delete_dataset(dataset_id: int, path: Path | None = None) -> None:
    """Removes a dataset and its records."""
    init_db(path)
    with connect(path) as conn:
        conn.execute("DELETE FROM records WHERE dataset_id = ?", (dataset_id,))
        conn.execute("DELETE FROM datasets WHERE id = ?", (dataset_id,))


def latest_dataset_id(path: Path | None = None) -> int | None:
    """The most recently uploaded dataset, or None if the store is empty."""
    datasets = list_datasets(path)
    return int(datasets.iloc[0]["id"]) if not datasets.empty else None


def dataset_meta(dataset_id: int, path: Path | None = None) -> dict | None:
    datasets = list_datasets(path)
    if datasets.empty:
        return None
    match = datasets[datasets["id"] == dataset_id]
    return match.iloc[0].to_dict() if not match.empty else None


def history_view(path: Path | None = None) -> pd.DataFrame:
    """Upload history formatted for display.

    The leading column is a **position number**, renumbered 1..N every time
    the list is rendered, so deleting an entry leaves no gap on screen.

    The underlying database id is deliberately not shown. Primary keys are
    permanent references and are never reused or renumbered -- if they were,
    a stored reference to dataset 4 would silently start pointing at
    different records after an unrelated delete. Gaps in the id sequence are
    the correct outcome of a deletion; they simply should not be on display.
    """
    datasets = list_datasets(path)
    if datasets.empty:
        return pd.DataFrame(columns=[
            "#", "Dataset", "Uploaded", "Rows", "Employees", "Period", "Source file"
        ])

    return pd.DataFrame({
        "#": range(1, len(datasets) + 1),
        "Dataset": datasets["name"].to_numpy(),
        "Uploaded": datasets["uploaded_at"].dt.strftime("%d %b %Y %H:%M").to_numpy(),
        "Rows": datasets["row_count"].map("{:,}".format).to_numpy(),
        "Employees": datasets["employee_count"].to_numpy(),
        "Period": (
            datasets["period_start"].dt.strftime("%d %b %Y").fillna("-")
            + " to "
            + datasets["period_end"].dt.strftime("%d %b %Y").fillna("-")
        ).to_numpy(),
        "Source file": datasets["source_filename"].fillna("-").to_numpy(),
    })


def dataset_labels(path: Path | None = None) -> dict[int, str]:
    """Maps each dataset id to a display label with its position number.

    Selectors need a stable key (the id) but a tidy label (the position), so
    both are produced here rather than being formatted at each call site.
    """
    datasets = list_datasets(path)
    if datasets.empty:
        return {}

    return {
        int(row["id"]): f"{position}. {row['name']}"
        for position, (_, row) in enumerate(datasets.iterrows(), start=1)
    }
