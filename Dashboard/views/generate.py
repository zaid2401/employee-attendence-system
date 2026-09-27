"""
Demonstration data generator.

Lets the system be shown working without a real HR export. Everything
produced here is clearly labelled as simulated, both on screen and in the
stored dataset name, so generated data can never be mistaken for a genuine
workforce record.

Monthly segregation is the default because it mirrors how HR data actually
arrives -- one export per payroll cycle -- and because it makes the upload
history and month-on-month comparison meaningful.
"""

from __future__ import annotations

import io
from datetime import date

import pandas as pd
import streamlit as st

from app import cleaning, database, generator, metrics, validation

from . import state, theme

SIMULATED_TAG = "[SIMULATED]"


def _to_excel_bytes(df: pd.DataFrame) -> bytes:
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="Attendance")
    return buffer.getvalue()


def _process_and_store(raw: pd.DataFrame, name: str, notes: str) -> tuple[int, int]:
    """Validates, cleans and stores one frame. Returns (dataset_id, row count)."""
    validated, report = validation.validate(raw)
    if not report.is_valid:
        raise ValueError(report.summary_line())

    clean_df, _ = cleaning.clean(validated)
    if clean_df.empty:
        raise ValueError("No usable rows after cleaning.")

    dataset_id = database.save_dataset(
        clean_df,
        name=f"{SIMULATED_TAG} {name}",
        source_filename="generated in demonstration mode",
        notes=notes,
    )
    return dataset_id, len(clean_df)


def render() -> None:
    st.title("Generate Demo Data")

    st.warning(
        "**Demonstration mode.** Data created here is *simulated* — it does not "
        "represent any real organisation or person. Every dataset generated is "
        f"stored with a `{SIMULATED_TAG}` prefix so it is never confused with a "
        "genuine upload.",
        icon="🧪",
    )

    st.caption(
        "Use this to demonstrate the system end to end without a real HR export, "
        "or to produce test data while developing."
    )

    # ------------------------------------------------------------------
    # Parameters
    # ------------------------------------------------------------------
    with st.form("generator_form"):
        st.markdown("### Workforce")
        c1, c2 = st.columns(2)
        num_employees = c1.number_input(
            "Number of employees", min_value=5, max_value=2000, value=120, step=10,
            help="Statistical tests need a reasonable sample. Below ~30 several "
                 "hypotheses will be skipped as untestable.",
        )
        seed = c2.number_input(
            "Random seed", min_value=0, max_value=99_999, value=42,
            help="The same seed always produces the same dataset, so a "
                 "demonstration is exactly reproducible.",
        )

        st.markdown("### Period")
        c1, c2 = st.columns(2)
        start_date = c1.date_input("Start date", value=date(2026, 1, 1))
        end_date = c2.date_input("End date", value=date(2026, 6, 30))

        st.markdown("### Realism")
        c1, c2 = st.columns(2)
        seasonality = c1.checkbox(
            "Apply seasonal variation", value=True,
            help="Raises absence during the monsoon and festival months and "
                 "lowers it at financial year end, so the monthly trend chart "
                 "shows a pattern worth discussing rather than flat noise.",
        )
        quality_issues = c2.checkbox(
            "Inject data quality issues", value=True,
            help="Adds missing values and duplicate rows, so the validation and "
                 "cleaning stages visibly catch something during a demonstration.",
        )

        st.markdown("### How to store the result")
        storage_mode = st.radio(
            "Storage",
            ["Separate dataset per month (recommended)", "One combined dataset"],
            help="Monthly segregation mirrors how HR data actually arrives — one "
                 "export per payroll cycle — and makes the upload history and "
                 "month-on-month comparison meaningful.",
        )

        submitted = st.form_submit_button("⚙️ Generate", type="primary")

    # ------------------------------------------------------------------
    # Generate
    # ------------------------------------------------------------------
    if submitted:
        settings = generator.GeneratorSettings(
            num_employees=int(num_employees),
            start_date=start_date,
            end_date=end_date,
            seed=int(seed),
            inject_quality_issues=quality_issues,
            apply_seasonality=seasonality,
        )

        problems = settings.validate()
        if problems:
            for problem in problems:
                st.error(problem)
            return

        with st.spinner("Generating attendance records…"):
            raw = generator.generate(settings)

        st.session_state["_generated"] = raw
        st.session_state["_generated_mode"] = storage_mode
        st.session_state["_generated_settings"] = settings

    raw = st.session_state.get("_generated")
    if raw is None:
        return

    settings = st.session_state["_generated_settings"]
    storage_mode = st.session_state["_generated_mode"]
    monthly = storage_mode.startswith("Separate")

    st.divider()
    st.markdown("### Generated")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Records", f"{len(raw):,}")
    c2.metric("Employees", f"{raw['Employee ID'].nunique():,}")
    c3.metric("Departments", f"{raw['Department'].nunique()}")
    c4.metric("Months", f"{len(generator.split_by_month(raw))}")

    st.markdown("**Monthly breakdown**")
    st.dataframe(generator.monthly_overview(raw), width="stretch", hide_index=True)

    # A quick look at the seasonal pattern before anything is committed
    preview_clean, _ = cleaning.clean(raw)
    trend = preview_clean.groupby("Month")["Is Present"].mean().mul(100).round(2)
    if len(trend) > 1:
        labels = (preview_clean.drop_duplicates("Month")
                  .set_index("Month")["Month Name"].reindex(trend.index))
        st.markdown("**Attendance trend in the generated data**")
        st.plotly_chart(
            theme.line_chart(labels.values, trend.values,
                             y_title="Attendance %", value_fmt="{:.1f}"),
            width="stretch",
        )
        st.caption(
            f"Spread across months: **{trend.max() - trend.min():.2f} percentage "
            "points.** With seasonal variation enabled, absence rises during the "
            "monsoon and festival months and falls at financial year end."
        )

    with st.expander("Preview raw records (first 100 rows)"):
        st.dataframe(raw.head(100), width="stretch", hide_index=True)

    # ------------------------------------------------------------------
    # Save
    # ------------------------------------------------------------------
    st.divider()
    st.markdown("### Save")

    chunks = generator.split_by_month(raw)

    if monthly:
        st.info(
            f"Will create **{len(chunks)} separate datasets**, one per month. "
            "The dashboard will switch to the most recent; use the sidebar "
            "selector to move between them.",
            icon="📅",
        )
    else:
        st.info(
            f"Will create **one dataset** covering the whole "
            f"{settings.start_date:%b %Y} – {settings.end_date:%b %Y} period.",
            icon="📦",
        )

    default_name = f"Demo {settings.start_date:%b %Y}"
    dataset_name = st.text_input(
        "Dataset name",
        value=default_name if not monthly else "Demo",
        help="Monthly datasets get the month appended automatically.",
    )

    save_column, download_column = st.columns(2)

    with save_column:
        if st.button("💾 Save to system", type="primary", width="stretch"):
            notes = (
                f"Simulated data. {settings.num_employees} employees, "
                f"seed {settings.seed}, "
                f"seasonality {'on' if settings.apply_seasonality else 'off'}, "
                f"quality issues {'on' if settings.inject_quality_issues else 'off'}."
            )

            created: list[tuple[int, str, int]] = []
            failures: list[str] = []

            try:
                if monthly:
                    progress = st.progress(0.0, text="Saving monthly datasets…")
                    for index, (period, label, frame) in enumerate(chunks, start=1):
                        try:
                            dataset_id, rows = _process_and_store(
                                frame, f"{dataset_name} — {label}", notes)
                            created.append((dataset_id, label, rows))
                        except ValueError as error:
                            failures.append(f"{label}: {error}")
                        progress.progress(index / len(chunks),
                                          text=f"Saved {label}")
                    progress.empty()
                else:
                    label = f"{settings.start_date:%b %Y} – {settings.end_date:%b %Y}"
                    dataset_id, rows = _process_and_store(
                        raw, f"{dataset_name} ({label})", notes)
                    created.append((dataset_id, label, rows))

            except Exception as error:                  # noqa: BLE001 - shown to user
                st.error(f"Could not save: {error}")
                return

            if created:
                state.set_active_dataset(created[-1][0])
                st.success(
                    f"Created **{len(created)} dataset(s)**, "
                    f"{sum(rows for _, _, rows in created):,} records in total."
                )
                st.dataframe(
                    pd.DataFrame([
                        {"#": position, "Period": label,
                         "Records stored": f"{rows:,}"}
                        for position, (_, label, rows) in enumerate(created, start=1)
                    ]),
                    width="stretch", hide_index=True,
                )
                st.caption(
                    "Switch between them using the **Active dataset** selector in "
                    "the sidebar, or manage them on the **Upload Data** page."
                )

            for failure in failures:
                st.warning(f"Skipped — {failure}")

    with download_column:
        st.download_button(
            "⬇️ Download as Excel",
            data=_to_excel_bytes(raw),
            file_name=f"simulated_attendance_{settings.start_date:%Y%m}"
                      f"_{settings.end_date:%Y%m}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
            help="Save the raw file to disk, then upload it through the Upload "
                 "page to demonstrate the validation flow.",
        )

    if monthly and chunks:
        with st.expander("Download individual months"):
            for period, label, frame in chunks:
                st.download_button(
                    f"⬇️ {label}  ({len(frame):,} records)",
                    data=_to_excel_bytes(frame),
                    file_name=f"simulated_attendance_{period}.xlsx",
                    mime="application/vnd.openxmlformats-officedocument."
                         "spreadsheetml.sheet",
                    key=f"dl_month_{period}",
                )
