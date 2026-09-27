"""
Shared application state: configuration, the active dataset, and filters.

Streamlit re-runs the whole script on every interaction, so anything
expensive must be cached and anything that should survive a click must
live in session state. Centralising that here keeps the page modules free
of caching concerns.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

# Make the app package importable when Streamlit runs this file directly.
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import business, cleaning, database, metrics, validation      # noqa: E402
from app.config import AppConfig, DATASET_DIR, ensure_directories      # noqa: E402

DEMO_RAW = DATASET_DIR / "raw_attendance_data.xlsx"


# ----------------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------------

def get_config() -> AppConfig:
    """The active configuration, held in session state so edits apply immediately."""
    if "config" not in st.session_state:
        st.session_state.config = AppConfig.load()
    return st.session_state.config


def set_config(config: AppConfig, persist: bool = True) -> None:
    st.session_state.config = config
    if persist:
        config.save()
    clear_derived_cache()


# ----------------------------------------------------------------------
# Dataset access
# ----------------------------------------------------------------------

@st.cache_data(show_spinner=False)
def _load_dataset_cached(dataset_id: int, _token: float) -> pd.DataFrame:
    """Reads a stored dataset.

    `_token` busts the cache when the store changes; it is not otherwise used.
    """
    return database.load_dataset(dataset_id)


def cache_token() -> float:
    return st.session_state.get("_cache_token", 0.0)


def bump_cache_token() -> None:
    st.session_state["_cache_token"] = cache_token() + 1.0


def clear_derived_cache() -> None:
    """Invalidates anything computed from the config or dataset."""
    bump_cache_token()


def available_datasets() -> pd.DataFrame:
    ensure_directories()
    return database.list_datasets()


def active_dataset_id() -> int | None:
    """The dataset currently being viewed, defaulting to the most recent upload."""
    datasets = available_datasets()
    if datasets.empty:
        st.session_state.pop("active_dataset_id", None)
        return None

    valid_ids = set(datasets["id"].astype(int))
    current = st.session_state.get("active_dataset_id")

    if current not in valid_ids:
        current = int(datasets.iloc[0]["id"])
        st.session_state.active_dataset_id = current

    return current


def set_active_dataset(dataset_id: int) -> None:
    st.session_state.active_dataset_id = int(dataset_id)
    clear_derived_cache()


def load_active() -> tuple[pd.DataFrame | None, dict | None]:
    """The active cleaned dataset and its metadata, or (None, None) if empty."""
    dataset_id = active_dataset_id()
    if dataset_id is None:
        return None, None

    df = _load_dataset_cached(dataset_id, cache_token())
    meta = database.dataset_meta(dataset_id)
    return df, meta


def has_data() -> bool:
    return active_dataset_id() is not None


# ----------------------------------------------------------------------
# Demo data
# ----------------------------------------------------------------------

def demo_available() -> bool:
    return DEMO_RAW.exists()


def load_demo_dataset() -> tuple[bool, str]:
    """Processes the bundled sample file and stores it.

    Lets the dashboard be explored before anyone has uploaded anything,
    which matters for a demonstration or a first run.
    """
    if not demo_available():
        return False, "No sample dataset is bundled with this installation."

    raw, report = validation.validate_file(DEMO_RAW, DEMO_RAW.name)
    if not report.is_valid:
        return False, "The bundled sample file failed validation."

    clean_df, _ = cleaning.clean(raw)
    dataset_id = database.save_dataset(
        clean_df, name="Sample dataset", source_filename=DEMO_RAW.name,
        notes="Simulated data bundled for demonstration.",
    )
    set_active_dataset(dataset_id)
    return True, f"Sample dataset loaded ({len(clean_df):,} records)."


# ----------------------------------------------------------------------
# Derived frames
# ----------------------------------------------------------------------

def employee_summary(df: pd.DataFrame) -> pd.DataFrame:
    return metrics.employee_summary(df)


def risk_register(df: pd.DataFrame, config: AppConfig) -> pd.DataFrame:
    summary = metrics.employee_summary(df)
    return business.build_risk_register(df, summary, config)


# ----------------------------------------------------------------------
# Filtering
# ----------------------------------------------------------------------

# (label, column, is_primary). Primary filters sit in the main row; the
# rest go behind a "More filters" expander to keep the page readable.
FILTER_SPECS = [
    ("Department", "Department", True),
    ("Month", "Month", True),
    ("Manager", "Manager", False),
    ("Designation", "Designation", False),
]


def _is_redundant(df: pd.DataFrame, field: str, against: list[str]) -> str | None:
    """Detects a filter that would partition the data identically to another.

    If every manager belongs to exactly one department and every department
    has exactly one manager, then filtering by Manager and filtering by
    Department give the same rows. Offering both is clutter that implies a
    drill-down the data cannot actually provide.

    Returns the name of the field it duplicates, or None.
    """
    for other in against:
        if other not in df.columns:
            continue
        pairs = df[[field, other]].drop_duplicates()
        if len(pairs) == df[field].nunique() == df[other].nunique():
            return other
    return None


def usable_filters(df: pd.DataFrame) -> tuple[list[tuple[str, str, bool]],
                                              list[tuple[str, str]]]:
    """Splits the filter list into those worth showing and those that are not.

    A filter earns its place only if it can actually change what is on
    screen. One that holds a single value, or that merely restates another
    filter, is dropped -- with the reason recorded so the omission can be
    explained rather than looking like a missing feature.
    """
    usable: list[tuple[str, str, bool]] = []
    skipped: list[tuple[str, str]] = []

    for label, field, primary in FILTER_SPECS:
        if field not in df.columns:
            continue

        distinct = df[field].nunique(dropna=True)

        if distinct < 2:
            only = df[field].dropna().astype(str).unique()
            value = only[0] if len(only) else "no values"
            skipped.append((label, f"this dataset covers only {value}"))
            continue

        duplicate_of = _is_redundant(df, field, [f for _, f, _ in usable])
        if duplicate_of:
            skipped.append(
                (label, f"each {duplicate_of.lower()} has exactly one "
                        f"{label.lower()}, so it would repeat the "
                        f"{duplicate_of} filter"))
            continue

        usable.append((label, field, primary))

    return usable, skipped


def _apply_multiselect(df: pd.DataFrame, label: str, field: str,
                       key: str) -> pd.DataFrame:
    """One filter control. An empty selection means 'all', not 'none'.

    Defaulting to every option selected produced a wall of chips -- twenty
    one of them for Designation -- that pushed the actual charts off screen.
    """
    options = sorted(df[field].dropna().astype(str).unique())
    chosen = st.multiselect(
        label, options, default=[], key=key,
        placeholder=f"All {label.lower()}s ({len(options)})",
    )
    if not chosen:
        return df
    return df[df[field].astype(str).isin(chosen)]


def filter_bar(df: pd.DataFrame, key_prefix: str = "") -> pd.DataFrame:
    """Renders the cross-filtering controls and returns the filtered frame.

    Placed above the charts rather than in a sidebar so the active
    selection is always visible next to the numbers it produced.
    """
    usable, skipped = usable_filters(df)

    if not usable:
        st.caption("No filters apply to this dataset.")
        return df

    filtered = df

    primary = [spec for spec in usable if spec[2]]
    secondary = [spec for spec in usable if not spec[2]]

    if primary:
        columns = st.columns(len(primary))
        for (label, field, _), column in zip(primary, columns):
            with column:
                filtered = _apply_multiselect(
                    filtered, label, field, f"{key_prefix}filter_{field}")

    if secondary:
        with st.expander("More filters"):
            columns = st.columns(len(secondary))
            for (label, field, _), column in zip(secondary, columns):
                with column:
                    filtered = _apply_multiselect(
                        filtered, label, field, f"{key_prefix}filter_{field}")

    if skipped:
        st.caption(
            "Hidden filters: "
            + "; ".join(f"**{label}** ({reason})" for label, reason in skipped)
            + "."
        )

    return filtered


def period_caption(df: pd.DataFrame) -> str:
    if df.empty or df["Date"].isna().all():
        return "No records in the current selection."
    return (f"{df['Date'].min():%d %b %Y} – {df['Date'].max():%d %b %Y} "
            f"· {df['Employee ID'].nunique():,} employees "
            f"· {len(df):,} records")


def require_data() -> tuple[pd.DataFrame, dict] | None:
    """Guard used at the top of every analysis page.

    Returns None and renders guidance when nothing has been uploaded, so
    pages never crash on an empty store.
    """
    df, meta = load_active()
    if df is None or df.empty:
        st.info(
            "**No dataset loaded.** Upload an attendance file on the **Upload "
            "Data** page, create simulated records on the **Generate Demo Data** "
            "page, or load the bundled sample below."
        )
        if demo_available() and st.button("Load sample dataset", type="primary"):
            ok, message = load_demo_dataset()
            st.success(message) if ok else st.error(message)
            st.rerun()
        return None
    return df, meta
