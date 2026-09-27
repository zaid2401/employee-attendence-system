"""
Reports page: generate and download the formatted Excel workbooks.

Reports are built on demand from the active dataset and the current
configuration, so they always reflect what is on screen rather than a
stale file left on disk by an earlier run.
"""

from __future__ import annotations

import streamlit as st

from app import metrics, reporting

from . import state

EXCEL_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def render() -> None:
    st.title("Reports")
    st.caption(
        "Formatted Excel workbooks ready to circulate. Every workbook includes an "
        "Assumptions sheet, because a cost figure without its assumptions is not auditable."
    )

    loaded = state.require_data()
    if loaded is None:
        return

    df, meta = loaded
    config = state.get_config()

    st.markdown(
        f"Generating from dataset **{meta['name']}** — {meta['row_count']:,} records, "
        f"{meta['employee_count']:,} employees."
    )

    with st.expander("Assumptions applied to these reports"):
        st.dataframe(
            __import__("pandas").DataFrame(config.assumptions_table(),
                                           columns=["Assumption", "Value"]),
            width="stretch", hide_index=True,
        )

    st.divider()

    if st.button("📊 Generate all reports", type="primary"):
        with st.spinner("Building workbooks…"):
            summary = metrics.employee_summary(df)
            st.session_state["_reports"] = reporting.build_all(df, summary, config)
        st.success("Reports generated.")

    reports = st.session_state.get("_reports")
    if not reports:
        st.info("Click **Generate all reports** to build the workbooks.")
        return

    st.markdown("### Download")

    st.download_button(
        "⬇️ Download all reports (ZIP)",
        data=reporting.bundle_zip(reports),
        file_name="HR_Analytics_Reports.zip",
        mime="application/zip",
        type="primary",
    )

    st.markdown("#### Individual reports")

    for filename, payload in reports.items():
        description = reporting.REPORT_BUILDERS.get(filename, "")
        with st.container(border=True):
            left, right = st.columns([3, 1])
            with left:
                st.markdown(f"**{filename.replace('_', ' ').replace('.xlsx', '')}**")
                st.caption(f"{description} · {len(payload) / 1024:,.0f} KB")
            with right:
                st.download_button(
                    "Download", data=payload, file_name=filename,
                    mime=EXCEL_MIME, key=f"dl_{filename}",
                )
