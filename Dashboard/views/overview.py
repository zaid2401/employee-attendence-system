"""
Overview page: attendance KPIs and the exploratory charts.

Everything here recomputes from the filtered slice, so the numbers always
agree with the active selection rather than quietly reporting the whole
period while the filters suggest otherwise.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app import metrics

from . import state, theme


def render() -> None:
    st.title("Attendance Overview")

    loaded = state.require_data()
    if loaded is None:
        return

    df, meta = loaded
    config = state.get_config()

    st.caption(f"Dataset **{meta['name']}** · uploaded {meta['uploaded_at']:%d %b %Y %H:%M}")

    filtered = state.filter_bar(df, key_prefix="overview_")

    if filtered.empty:
        st.warning("No records match the selected filters. Widen a filter to continue.")
        return

    st.caption(state.period_caption(filtered))

    # ------------------------------------------------------------------
    # KPI cards
    # ------------------------------------------------------------------
    kpis = metrics.headline_kpis(filtered)

    k1, k2, k3, k4, k5, k6 = st.columns(6)
    k1.metric("Employees", f"{kpis['total_employees']:,}")
    k2.metric("Present Days", f"{kpis['present_days']:,}")
    k3.metric("Absent Days", f"{kpis['absent_days']:,}")
    k4.metric("Attendance %", f"{kpis['attendance_pct']:.1f}%")
    k5.metric("Avg Working Hours", f"{kpis['avg_working_hours']:.2f}")
    k6.metric(
        "Avg Performance",
        f"{kpis['avg_performance']:.2f} / {config.performance_scale_max:g}"
        if pd.notna(kpis["avg_performance"]) else "n/a",
    )

    st.divider()

    # ------------------------------------------------------------------
    # Attendance by department and over time
    # ------------------------------------------------------------------
    left, right = st.columns(2)

    with left:
        st.markdown("**Attendance % by Department**")
        by_department = (filtered.groupby("Department")["Is Present"]
                         .mean().mul(100).sort_values(ascending=False))
        st.plotly_chart(
            theme.bar_chart(by_department.index, by_department.values,
                            value_fmt="{:.1f}%", y_title="Attendance %"),
            width="stretch",
        )

    with right:
        # The trend granularity follows the data. A dataset covering one month
        # has no monthly trend to show, but it does have a daily one -- which
        # is more useful to a line manager anyway, since it exposes the
        # weekday pattern that a monthly average hides.
        months = filtered["Month"].nunique()

        if months >= 2:
            st.markdown("**Monthly Attendance Trend**")
            trend = filtered.groupby("Month")["Is Present"].mean().mul(100).round(1)
            labels = (filtered.drop_duplicates("Month")
                      .set_index("Month")["Month Name"]
                      .reindex(trend.index).fillna(trend.index.to_series()))
            st.plotly_chart(
                theme.line_chart(labels.values, trend.values,
                                 y_title="Attendance %", value_fmt="{:.1f}"),
                width="stretch",
            )
        else:
            st.markdown("**Daily Attendance Trend**")
            daily = (filtered.groupby(filtered["Date"].dt.normalize())["Is Present"]
                     .mean().mul(100).round(1).sort_index())
            if len(daily) < 2:
                st.info("Not enough days in the current selection to plot a trend.")
            else:
                st.plotly_chart(
                    theme.line_chart([d.strftime("%d %b") for d in daily.index],
                                     daily.values, y_title="Attendance %",
                                     value_fmt="{:.0f}"),
                    width="stretch",
                )
                weekday = (filtered.groupby("Weekday")["Is Present"].mean() * 100)
                if not weekday.empty:
                    worst = weekday.idxmin()
                    st.caption(
                        f"Showing daily figures because this dataset covers a "
                        f"single month. Weakest weekday: **{worst}** "
                        f"({weekday.min():.1f}%)."
                    )

    # ------------------------------------------------------------------
    # Leave and performance
    # ------------------------------------------------------------------
    left, right = st.columns(2)

    with left:
        st.markdown("**Leave Type Distribution**")
        leave = metrics.leave_breakdown(filtered)
        if leave.empty:
            st.info("No leave records in the current selection.")
        else:
            st.plotly_chart(
                theme.donut_chart(leave["Leave Type"], leave["Days"]),
                width="stretch",
            )

    with right:
        st.markdown("**Performance Rating Distribution**")
        ratings = filtered["Performance Rating"].dropna()
        if ratings.empty:
            st.info("No performance ratings in this dataset.")
        else:
            counts = ratings.value_counts().sort_index()
            st.plotly_chart(
                theme.bar_chart([f"{int(r)}" for r in counts.index], counts.values,
                                color=theme.SERIES_2, value_fmt="{:,.0f}",
                                y_title="Records"),
                width="stretch",
            )

    # ------------------------------------------------------------------
    # Hours, overtime and punctuality
    # ------------------------------------------------------------------
    left, right = st.columns(2)

    with left:
        st.markdown("**Working Hours vs Overtime by Department**")
        present = filtered[filtered["Is Present"] == 1]
        if present.empty:
            st.info("No present-day records in the current selection.")
        else:
            hours = present.groupby("Department").agg(
                avg_hours=("Working Hours", "mean"),
                avg_overtime=("Overtime Hours", "mean"),
            ).sort_values("avg_hours", ascending=False)
            st.plotly_chart(
                theme.grouped_bar(
                    hours.index,
                    {"Avg working hours": hours["avg_hours"].round(2),
                     "Avg overtime hours": hours["avg_overtime"].round(2)},
                    y_title="Hours",
                ),
                width="stretch",
            )

    with right:
        st.markdown("**Late Arrivals by Department**")
        st.caption(
            "Raw counts track department size as much as behaviour, so the "
            "per-employee rate is shown alongside."
        )
        late = filtered.groupby("Department").agg(
            total=("Is Late", "sum"),
            employees=("Employee ID", "nunique"),
        )
        late["per_employee"] = (late["total"] / late["employees"]).round(1)
        late = late.sort_values("per_employee", ascending=False)
        st.plotly_chart(
            theme.bar_chart(late.index, late["per_employee"],
                            color=theme.WARNING, value_fmt="{:.1f}",
                            y_title="Late arrivals per employee"),
            width="stretch",
        )

    # ------------------------------------------------------------------
    # Rankings
    # ------------------------------------------------------------------
    summary = metrics.employee_summary(filtered)

    left, right = st.columns(2)

    with left:
        st.markdown("**Top 10 by Attendance**")
        top = summary.nlargest(10, "Attendance Percentage")
        st.plotly_chart(
            theme.bar_chart(top["Employee Name"], top["Attendance Percentage"],
                            color=theme.POSITIVE, value_fmt="{:.1f}%",
                            y_title="Attendance %", horizontal=True),
            width="stretch",
        )

    with right:
        st.markdown("**Highest Absenteeism**")
        worst = summary.nlargest(10, "Days Absent")
        st.plotly_chart(
            theme.bar_chart(worst["Employee Name"], worst["Days Absent"],
                            color=theme.CRITICAL, value_fmt="{:,.0f}",
                            y_title="Days absent", horizontal=True),
            width="stretch",
        )

    st.divider()

    # ------------------------------------------------------------------
    # Table view -- the accessible alternative to reading values off charts
    # ------------------------------------------------------------------
    st.markdown("### Employee Summary")

    display_columns = [c for c in [
        "Employee ID", "Employee Name", "Department", "Designation", "Manager",
        "Attendance Percentage", "Days Present", "Days Absent", "Total Leaves",
        "Late Arrival Count", "Average Working Hours", "Overtime Total",
        "Average Performance Rating", "Salary",
    ] if c in summary.columns]

    st.dataframe(summary[display_columns], width="stretch", hide_index=True, height=420)

    st.download_button(
        "Download this table (CSV)",
        data=summary[display_columns].to_csv(index=False).encode("utf-8"),
        file_name="employee_summary_filtered.csv",
        mime="text/csv",
    )
