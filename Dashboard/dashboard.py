"""
Employee Attendance Analysis and Performance Monitoring System
----------------------------------------------------------------
Streamlit application entry point.

Run (from the Dashboard/ folder):
    python -m streamlit run dashboard.py

This file owns navigation and the shared sidebar only. All analysis lives
in the `app` package at the project root, and each page lives in `views/`.
The same `app` package backs the command-line pipeline in `Python/`, so
there is exactly one implementation of every calculation.
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

# Allow `from app import ...` when Streamlit executes this file directly.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import ensure_directories                               # noqa: E402
from views import (business_view, generate, overview, reports_view,     # noqa: E402
                   settings_view, state, upload)

st.set_page_config(
    page_title="HR Attendance & Performance Analytics",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

ensure_directories()


def sidebar() -> None:
    """Dataset context and quick actions, shown on every page."""
    config = state.get_config()

    with st.sidebar:
        st.markdown(f"### {config.company_name}")
        st.caption("HR Attendance & Performance Analytics")
        st.divider()

        datasets = state.available_datasets()

        if datasets.empty:
            st.warning("No dataset loaded.")
            st.caption(
                "Upload a file on the **Upload Data** page, or create simulated "
                "records on the **Generate Demo Data** page."
            )
            if state.demo_available():
                if st.button("Load sample dataset", width="stretch"):
                    ok, message = state.load_demo_dataset()
                    (st.success if ok else st.error)(message)
                    st.rerun()
        else:
            active_id = state.active_dataset_id()
            # Labelled by list position rather than database id, so a deletion
            # leaves no gap in the numbering the user sees.
            options = {
                int(row["id"]): f"{position}. {row['name']}"
                for position, (_, row) in enumerate(datasets.iterrows(), start=1)
            }
            chosen = st.selectbox(
                "Active dataset", list(options.keys()),
                format_func=lambda i: options[i],
                index=list(options.keys()).index(active_id) if active_id in options else 0,
            )
            if chosen != active_id:
                state.set_active_dataset(chosen)
                st.rerun()

            meta = next((r for _, r in datasets.iterrows() if int(r["id"]) == chosen), None)
            if meta is not None:
                st.caption(
                    f"**{meta['row_count']:,}** records · "
                    f"**{meta['employee_count']:,}** employees"
                )
                if meta["period_start"] is not None and meta["period_end"] is not None:
                    try:
                        st.caption(
                            f"{meta['period_start']:%d %b %Y} – {meta['period_end']:%d %b %Y}"
                        )
                    except (TypeError, ValueError):
                        pass

        st.divider()
        st.caption(
            "No machine learning is used. Every figure traces to an explicit, "
            "auditable calculation."
        )


def main() -> None:
    sidebar()

    pages = [
        st.Page(upload.render, title="Upload Data", icon="📤", url_path="upload"),
        st.Page(generate.render, title="Generate Demo Data", icon="🧪",
                url_path="generate"),
        # The default page is served at "/", so it must not declare a url_path.
        st.Page(overview.render, title="Overview", icon="📊", default=True),
        st.Page(business_view.render, title="Business Impact", icon="💰", url_path="business"),
        st.Page(reports_view.render, title="Reports", icon="📑", url_path="reports"),
        st.Page(settings_view.render, title="Settings", icon="⚙️", url_path="settings"),
    ]

    st.navigation(pages).run()


if __name__ == "__main__":
    main()
