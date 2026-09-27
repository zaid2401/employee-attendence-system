"""
Upload page: bring your own attendance data.

The flow is deliberately three-stage -- validate, review, then commit.
Users see exactly what the system found wrong and what it intends to fix
*before* anything is stored, rather than discovering it afterwards.
"""

from __future__ import annotations

import io

import pandas as pd
import streamlit as st

from app import cleaning, database, schema, validation

from . import state

SEVERITY_ICON = {"error": "🔴", "warning": "🟠", "info": "🔵"}


def _template_bytes() -> bytes:
    """An Excel template with correct headers, example rows and a spec sheet."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        schema.build_template().to_excel(writer, index=False, sheet_name="Attendance Data")
        schema.schema_reference().to_excel(writer, index=False, sheet_name="Column Reference")
    return buffer.getvalue()


def _render_report(report: validation.ValidationReport) -> None:
    """Shows the validation outcome with the headline first."""
    if report.is_valid:
        (st.success if not report.warnings else st.warning)(report.summary_line())
    else:
        st.error(report.summary_line())

    left, middle, right = st.columns(3)
    left.metric("Rows detected", f"{report.row_count:,}")
    middle.metric("Columns detected", report.column_count)
    right.metric("Financial analysis", "Available" if report.can_cost else "Unavailable")

    if not report.issues:
        return

    st.markdown("**Validation findings**")
    for issue in sorted(report.issues,
                        key=lambda i: {"error": 0, "warning": 1, "info": 2}.get(i.severity, 3)):
        icon = SEVERITY_ICON.get(issue.severity, "•")
        rows = f" — {issue.affected_rows:,} row(s)" if issue.affected_rows else ""
        with st.container(border=True):
            st.markdown(f"{icon} **{issue.message}**{rows}")
            if issue.detail:
                st.caption(issue.detail)


def render() -> None:
    st.title("Upload Data")
    st.caption(
        "Upload your organisation's attendance export. The file is validated "
        "before anything is stored, and you see what will be repaired first."
    )

    # ------------------------------------------------------------------
    # Format guidance
    # ------------------------------------------------------------------
    with st.expander("Required file format", expanded=False):
        st.markdown(
            f"Accepted formats: **.xlsx**, **.xls**, **.csv**, **.tsv**.\n\n"
            f"Only **{len(schema.REQUIRED_COLUMNS)} columns are required** — "
            f"`{'`, `'.join(schema.REQUIRED_COLUMNS)}`. Everything else is "
            "optional and will be filled with safe defaults if absent, though "
            "some analysis is unavailable without it (financial impact needs "
            "`Salary`, for example).\n\n"
            "Column headers are matched loosely, so `emp_id`, `Employee Code` "
            "and `Employee ID` are all understood. Attendance values such as "
            "`P`, `Present` and `1` are normalised automatically."
        )
        st.dataframe(schema.schema_reference(), width="stretch", hide_index=True)

    st.download_button(
        "⬇️ Download blank template (.xlsx)",
        data=_template_bytes(),
        file_name="attendance_upload_template.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        help="A correctly shaped file with example rows and a column reference sheet.",
    )

    st.divider()

    # ------------------------------------------------------------------
    # Upload and validate
    # ------------------------------------------------------------------
    uploaded = st.file_uploader(
        "Choose an attendance file",
        type=["xlsx", "xls", "xlsm", "csv", "tsv", "txt"],
        help="The file is processed in memory and stored locally in data/attendance.db.",
    )

    if uploaded is not None:
        with st.spinner("Validating…"):
            raw, report = validation.validate_file(uploaded, uploaded.name)

        _render_report(report)

        if report.is_valid:
            with st.spinner("Cleaning…"):
                clean_df, clean_report = cleaning.clean(raw)

            if clean_df.empty:
                st.error(
                    "No usable rows survived cleaning. Every row was dropped for "
                    "an unreadable date, an invalid status, or a blank employee ID."
                )
                return

            st.markdown("### What cleaning will do")
            st.dataframe(clean_report.to_frame(), width="stretch", hide_index=True)

            with st.expander("Preview cleaned data (first 100 rows)"):
                st.dataframe(clean_df.head(100), width="stretch", hide_index=True)

            st.markdown("### Save to the system")
            name_column, notes_column = st.columns([1, 2])
            default_name = uploaded.name.rsplit(".", 1)[0][:60]
            dataset_name = name_column.text_input("Dataset name", value=default_name)
            notes = notes_column.text_input("Notes (optional)",
                                            placeholder="e.g. Q1 FY26 export from HRMS")

            if st.button("✅ Save and analyse", type="primary"):
                if not dataset_name.strip():
                    st.error("Give the dataset a name so you can find it later.")
                    return

                dataset_id = database.save_dataset(
                    clean_df,
                    name=dataset_name.strip(),
                    source_filename=uploaded.name,
                    notes=notes.strip(),
                )
                state.set_active_dataset(dataset_id)
                st.success(
                    f"Saved **{dataset_name.strip()}** — {len(clean_df):,} records, "
                    f"{clean_df['Employee ID'].nunique():,} employees. "
                    "Open **Overview** to see the analysis."
                )
                st.balloons()

    st.divider()

    # ------------------------------------------------------------------
    # History
    # ------------------------------------------------------------------
    st.markdown("### Upload history")
    datasets = state.available_datasets()

    if datasets.empty:
        st.caption("Nothing stored yet.")
        if state.demo_available():
            st.markdown(
                "No data of your own to hand? Load the bundled **simulated sample** "
                "to explore what the system produces."
            )
            if st.button("Load sample dataset"):
                ok, message = state.load_demo_dataset()
                (st.success if ok else st.error)(message)
                st.rerun()
        return

    st.dataframe(database.history_view(), width="stretch", hide_index=True)

    active_id = state.active_dataset_id()
    # Labelled by list position, not by database id -- see database.history_view()
    options = {
        int(row["id"]): f"{position}. {row['name']} ({row['row_count']:,} rows)"
        for position, (_, row) in enumerate(datasets.iterrows(), start=1)
    }

    select_column, delete_column = st.columns([3, 1])

    with select_column:
        chosen = st.selectbox(
            "Active dataset", list(options.keys()),
            format_func=lambda i: options[i],
            index=list(options.keys()).index(active_id) if active_id in options else 0,
        )
        if chosen != active_id:
            state.set_active_dataset(chosen)
            st.rerun()

    with delete_column:
        st.write("")
        st.write("")
        if st.button("🗑️ Delete", help="Permanently removes the selected dataset."):
            st.session_state["_pending_delete"] = chosen

    # Deletion is irreversible, so it takes a second, explicit confirmation.
    pending = st.session_state.get("_pending_delete")
    if pending is not None:
        st.warning(
            f"Delete **{options.get(pending, 'this dataset')}**? "
            "This removes its records permanently and cannot be undone."
        )
        confirm, cancel = st.columns(2)
        if confirm.button("Yes, delete permanently", type="primary"):
            database.delete_dataset(pending)
            st.session_state.pop("_pending_delete", None)
            st.session_state.pop("active_dataset_id", None)
            state.clear_derived_cache()
            st.success(f"Deleted **{options.get(pending, 'dataset')}**.")
            st.rerun()
        if cancel.button("Cancel"):
            st.session_state.pop("_pending_delete", None)
            st.rerun()
