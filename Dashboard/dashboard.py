"""
Employee Attendance Analysis and Performance Monitoring System
----------------------------------------------------------------
Script: dashboard.py

Purpose:
    Interactive HR analytics dashboard built in pure Python with Streamlit
    and Plotly: KPI cards, cross-filtering slicers (Department / Month /
    Manager / Designation), eight charts, and a filtered summary table.

Input:
    ../Dataset/cleaned_attendance_data.xlsx

Run (from the Dashboard/ folder):
    python -m streamlit run dashboard.py
"""

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# ---------------------------------------------------------------------------
# Paths — resolved relative to this file so the app runs from any directory
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DATASET_DIR = BASE_DIR.parent / "Dataset"
CLEAN_PATH = DATASET_DIR / "cleaned_attendance_data.xlsx"
RISK_PATH = BASE_DIR.parent / "Reports" / "Business_Impact_Analysis.xlsx"

# ---------------------------------------------------------------------------
# Chart palette — categorical slots assigned in fixed order, never cycled.
# Sub-3:1 slots (aqua, yellow) always ship visible direct labels.
# ---------------------------------------------------------------------------
SERIES_1 = "#2a78d6"   # blue
SERIES_2 = "#eb6834"   # orange
SERIES_3 = "#1baf7a"   # aqua
SERIES_4 = "#eda100"   # yellow

SURFACE = "#fcfcfb"
INK_PRIMARY = "#0b0b0b"
INK_SECONDARY = "#52514e"
INK_MUTED = "#898781"
GRIDLINE = "#e1e0d9"
BASELINE = "#c3c2b7"

FONT_FAMILY = 'system-ui, -apple-system, "Segoe UI", sans-serif'

st.set_page_config(
    page_title="HR Attendance & Performance Dashboard",
    page_icon="📊",
    layout="wide",
)


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------
@st.cache_data
def load_data():
    """Loads the cleaned dataset. Cached so slicer changes don't re-read Excel."""
    df = pd.read_excel(CLEAN_PATH)
    df["Date"] = pd.to_datetime(df["Date"])
    return df


@st.cache_data
def load_risk_register():
    """Loads the cost/risk output of business_metrics.py.

    Returns None rather than raising if the file is absent, so the dashboard
    still runs for anyone who has not yet executed that script.
    """
    if not RISK_PATH.exists():
        return None
    return pd.read_excel(RISK_PATH, sheet_name="Employee Risk Register")


def style_axes(fig, show_y_grid=True, y_title="", x_title=""):
    """Applies the shared chart chrome: recessive grid, hairline baseline, muted ink."""
    fig.update_layout(
        paper_bgcolor=SURFACE,
        plot_bgcolor=SURFACE,
        font=dict(family=FONT_FAMILY, color=INK_SECONDARY, size=12),
        margin=dict(l=10, r=10, t=10, b=10),
        showlegend=False,
        hoverlabel=dict(font_family=FONT_FAMILY, bgcolor="#ffffff",
                        bordercolor=BASELINE, font_color=INK_PRIMARY),
    )
    fig.update_xaxes(
        title_text=x_title, showgrid=False, linecolor=BASELINE, linewidth=1,
        tickfont=dict(color=INK_MUTED), title_font=dict(color=INK_MUTED, size=11),
    )
    fig.update_yaxes(
        title_text=y_title, showgrid=show_y_grid, gridcolor=GRIDLINE, gridwidth=1,
        zeroline=False, linecolor="rgba(0,0,0,0)",
        tickfont=dict(color=INK_MUTED), title_font=dict(color=INK_MUTED, size=11),
    )
    return fig


def bar_chart(categories, values, color=SERIES_1, value_fmt="{:.1f}",
              y_title="", horizontal=False):
    """Single-series bar with 4px rounded data-ends and direct value labels.

    Single series means no legend is needed — the chart title names it.
    """
    labels = [value_fmt.format(v) for v in values]
    if horizontal:
        fig = go.Figure(go.Bar(
            y=categories, x=values, orientation="h", marker_color=color,
            marker_cornerradius=4, text=labels, textposition="outside",
            textfont=dict(color=INK_SECONDARY, size=11),
            hovertemplate="%{y}<br>%{x}<extra></extra>",
        ))
        fig.update_layout(yaxis=dict(autorange="reversed"))
        fig = style_axes(fig, show_y_grid=False, x_title=y_title)
        fig.update_xaxes(showgrid=True, gridcolor=GRIDLINE)
    else:
        fig = go.Figure(go.Bar(
            x=categories, y=values, marker_color=color, marker_cornerradius=4,
            text=labels, textposition="outside",
            textfont=dict(color=INK_SECONDARY, size=11),
            hovertemplate="%{x}<br>%{y}<extra></extra>",
        ))
        fig = style_axes(fig, y_title=y_title)
    fig.update_layout(bargap=0.35, height=340)
    return fig


# ---------------------------------------------------------------------------
# Load data + filter row (kept above the charts, not in a sidebar, so the
# active selection is always visible alongside the numbers it produced)
# ---------------------------------------------------------------------------
df = load_data()

st.title("Employee Attendance & Performance Dashboard")

f1, f2, f3, f4 = st.columns(4)


def multiselect_all(container, label, options):
    """A slicer that defaults to 'everything selected'."""
    options = sorted(options)
    return container.multiselect(label, options, default=options,
                                 placeholder=f"All {label.lower()}s")


sel_dept = multiselect_all(f1, "Department", df["Department"].unique())
sel_month = multiselect_all(f2, "Month", df["Month"].unique())
sel_manager = multiselect_all(f3, "Manager", df["Manager"].unique())
sel_designation = multiselect_all(f4, "Designation", df["Designation"].unique())

filtered = df[
    df["Department"].isin(sel_dept)
    & df["Month"].isin(sel_month)
    & df["Manager"].isin(sel_manager)
    & df["Designation"].isin(sel_designation)
]

st.caption(
    f"{filtered['Date'].min():%d %b %Y} – {filtered['Date'].max():%d %b %Y}"
    if len(filtered) else "No data for the current filter selection."
)

if filtered.empty:
    st.warning("No records match the selected filters. Widen a filter to continue.")
    st.stop()

# ---------------------------------------------------------------------------
# KPI cards
# ---------------------------------------------------------------------------
total_employees = filtered["Employee ID"].nunique()
present_days = int(filtered["Is Present"].sum())
absent_days = int(filtered["Is Absent"].sum())
attendance_pct = filtered["Is Present"].mean() * 100
avg_hours = filtered.loc[filtered["Working Hours"] > 0, "Working Hours"].mean()
avg_rating = filtered["Performance Rating"].mean()

k1, k2, k3, k4, k5, k6 = st.columns(6)
k1.metric("Total Employees", f"{total_employees:,}")
k2.metric("Present Days", f"{present_days:,}")
k3.metric("Absent Days", f"{absent_days:,}")
k4.metric("Attendance %", f"{attendance_pct:.1f}%")
k5.metric("Avg Working Hours", f"{avg_hours:.2f}")
k6.metric("Avg Performance", f"{avg_rating:.2f} / 5")

st.divider()

# ---------------------------------------------------------------------------
# Row 1 — Department attendance + monthly trend
# ---------------------------------------------------------------------------
c1, c2 = st.columns(2)

with c1:
    st.subheader("Attendance % by Department")
    dept_att = (
        filtered.groupby("Department")["Is Present"].mean().mul(100)
        .sort_values(ascending=False)
    )
    st.plotly_chart(
        bar_chart(dept_att.index, dept_att.values, value_fmt="{:.1f}%", y_title="Attendance %"),
        width='stretch',
    )

with c2:
    st.subheader("Monthly Attendance Trend")
    trend = filtered.groupby("Month")["Is Present"].mean().mul(100)
    fig = go.Figure(go.Scatter(
        x=trend.index, y=trend.values, mode="lines+markers",
        line=dict(color=SERIES_1, width=2),
        marker=dict(size=9, color=SERIES_1, line=dict(width=2, color=SURFACE)),
        hovertemplate="%{x}<br>%{y:.1f}%<extra></extra>",
    ))
    fig = style_axes(fig, y_title="Attendance %")
    fig.update_layout(height=340, hovermode="x unified")
    st.plotly_chart(fig, width='stretch')

# ---------------------------------------------------------------------------
# Row 2 — Leave distribution + performance rating distribution
# ---------------------------------------------------------------------------
c3, c4 = st.columns(2)

with c3:
    st.subheader("Leave Type Distribution")
    leaves = filtered[filtered["Attendance Status"] == "Leave"]["Leave Type"].value_counts()
    if leaves.empty:
        st.info("No leave records in the current selection.")
    else:
        # Direct labels on every segment — required because two of these slots
        # sit below 3:1 contrast on the light surface.
        fig = go.Figure(go.Pie(
            labels=leaves.index, values=leaves.values, hole=0.55,
            marker=dict(colors=[SERIES_1, SERIES_2, SERIES_3, SERIES_4][:len(leaves)],
                        line=dict(color=SURFACE, width=2)),
            textinfo="label+percent", textposition="outside",
            hovertemplate="%{label}<br>%{value} days<extra></extra>",
        ))
        fig.update_layout(
            paper_bgcolor=SURFACE, plot_bgcolor=SURFACE, showlegend=False, height=340,
            margin=dict(l=10, r=10, t=10, b=10),
            font=dict(family=FONT_FAMILY, color=INK_SECONDARY, size=12),
        )
        st.plotly_chart(fig, width='stretch')

with c4:
    st.subheader("Performance Rating Distribution")
    ratings = filtered["Performance Rating"].dropna().value_counts().sort_index()
    st.plotly_chart(
        bar_chart([f"{int(r)}" for r in ratings.index], ratings.values,
                  value_fmt="{:,.0f}", y_title="Records"),
        width='stretch',
    )

# ---------------------------------------------------------------------------
# Row 3 — Working hours vs overtime + late arrivals
# ---------------------------------------------------------------------------
c5, c6 = st.columns(2)

with c5:
    st.subheader("Working Hours vs Overtime by Department")
    present = filtered[filtered["Attendance Status"] == "Present"]
    hours = present.groupby("Department").agg(
        avg_hours=("Working Hours", "mean"),
        avg_overtime=("Overtime Hours", "mean"),
    ).sort_values("avg_hours", ascending=False)

    # Two series -> legend is always present, so identity is never color-alone.
    fig = go.Figure()
    fig.add_bar(x=hours.index, y=hours["avg_hours"], name="Avg working hours",
                marker_color=SERIES_1, marker_cornerradius=4,
                hovertemplate="%{x}<br>%{y:.2f} hrs<extra>Avg working hours</extra>")
    fig.add_bar(x=hours.index, y=hours["avg_overtime"], name="Avg overtime hours",
                marker_color=SERIES_2, marker_cornerradius=4,
                hovertemplate="%{x}<br>%{y:.2f} hrs<extra>Avg overtime hours</extra>")
    fig = style_axes(fig, y_title="Hours")
    fig.update_layout(
        height=340, bargap=0.35, barmode="group", showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=1.0, x=0,
                    font=dict(color=INK_SECONDARY, size=11)),
    )
    st.plotly_chart(fig, width='stretch')

with c6:
    st.subheader("Late Arrivals by Department")
    late = filtered.groupby("Department")["Is Late"].sum().sort_values(ascending=False)
    st.plotly_chart(
        bar_chart(late.index, late.values, value_fmt="{:,.0f}", y_title="Late arrivals"),
        width='stretch',
    )

# ---------------------------------------------------------------------------
# Row 4 — Top 10 employees by attendance + salary by department
# ---------------------------------------------------------------------------
c7, c8 = st.columns(2)

with c7:
    st.subheader("Top 10 Employees by Attendance")
    emp_att = (
        filtered.groupby(["Employee ID", "Employee Name"])["Is Present"].mean()
        .mul(100).sort_values(ascending=False).head(10).reset_index()
    )
    st.plotly_chart(
        bar_chart(emp_att["Employee Name"], emp_att["Is Present"],
                  value_fmt="{:.1f}%", y_title="Attendance %", horizontal=True),
        width='stretch',
    )

with c8:
    st.subheader("Average Salary by Department")
    emp_salary = filtered.groupby(["Employee ID", "Department"], as_index=False)["Salary"].first()
    dept_salary = emp_salary.groupby("Department")["Salary"].mean().sort_values(ascending=False)
    st.plotly_chart(
        bar_chart(dept_salary.index, dept_salary.values,
                  value_fmt="{:,.0f}", y_title="Average salary"),
        width='stretch',
    )

st.divider()

# ---------------------------------------------------------------------------
# Business impact — the management view. Attendance percentages tell HR what
# happened; these figures tell the executive committee what it cost and who
# needs intervention, which is the decision the dashboard exists to support.
# ---------------------------------------------------------------------------
st.subheader("Business Impact & Risk")

risk_register = load_risk_register()

if risk_register is None:
    st.info(
        "Run `python business_metrics.py` from the Python/ folder to generate "
        "the cost and risk analysis, then reload this page."
    )
else:
    # Scoped to the employees currently selected by the slicers so this section
    # stays consistent with every chart above it.
    selected_ids = filtered["Employee ID"].unique()
    risk_view = risk_register[risk_register["Employee ID"].isin(selected_ids)]

    high_risk_n = int((risk_view["Risk Category"] == "High").sum())

    b1, b2, b3, b4 = st.columns(4)
    b1.metric("Cost of Absenteeism",
              f"₹{risk_view['Cost of Absenteeism'].sum():,.0f}", help="6-month period")
    b2.metric("Overtime Cost",
              f"₹{risk_view['Overtime Cost'].sum():,.0f}",
              help="Charged at 2× ordinary wage (Factories Act, 1948)")
    b3.metric("Annualised Impact",
              f"₹{risk_view['Total Cost Impact'].sum() * 2:,.0f}",
              help="6-month total projected to 12 months")
    b4.metric("High-Risk Employees",
              f"{high_risk_n}", help=f"Out of {len(risk_view)} employees in selection")

    st.write("")
    c1, c2 = st.columns(2)

    with c1:
        st.markdown("**Bradford Factor bands**")
        st.caption(
            "Bradford Factor = S² × D, where S is the number of separate absence "
            "spells and D is total days absent. It penalises frequent short "
            "absences far more heavily than one long absence, because scattered "
            "one-day absences are harder to plan around."
        )
        band_order = ["Acceptable", "Concern", "Serious Concern", "Critical"]
        band_counts = (
            risk_view["Bradford Band"].value_counts()
            .reindex(band_order).fillna(0).astype(int)
        )
        band_colors = ["#4FA37D", "#E0A458", "#C9782E", "#B23A48"]
        fig = go.Figure(go.Bar(
            x=band_counts.index, y=band_counts.values,
            marker_color=band_colors, marker_cornerradius=4,
            text=[str(v) for v in band_counts.values], textposition="outside",
            textfont=dict(color=INK_SECONDARY, size=11),
            hovertemplate="%{x}<br>%{y} employees<extra></extra>",
        ))
        fig = style_axes(fig, y_title="Employees")
        fig.update_layout(bargap=0.35, height=340)
        st.plotly_chart(fig, width='stretch')

    with c2:
        st.markdown("**Cost impact by department**")
        st.caption(
            "Absence cost is wages paid for days that produced no output; "
            "overtime cost is a direct cash outflow at the statutory premium rate."
        )
        dept_cost = (
            risk_view.groupby("Department")[["Cost of Absenteeism", "Overtime Cost"]]
            .sum().sort_values("Overtime Cost", ascending=False)
        )
        fig = go.Figure()
        fig.add_bar(x=dept_cost.index, y=dept_cost["Cost of Absenteeism"],
                    name="Absence", marker_color=SERIES_2, marker_cornerradius=4)
        fig.add_bar(x=dept_cost.index, y=dept_cost["Overtime Cost"],
                    name="Overtime", marker_color=SERIES_1, marker_cornerradius=4)
        fig = style_axes(fig, y_title="Cost (₹)")
        # Two series here, so unlike the single-series charts a legend is needed
        fig.update_layout(barmode="group", bargap=0.3, height=340, showlegend=True,
                          legend=dict(orientation="h", yanchor="bottom", y=1.02,
                                      xanchor="left", x=0))
        st.plotly_chart(fig, width='stretch')

    st.markdown("**HR watchlist — employees flagged for intervention**")
    st.caption(
        "Risk score is rule-based and fully auditable: low attendance (30), "
        "Bradford Factor above the formal-warning trigger (25), below-par "
        "performance (20), excess overtime as a burnout signal (15), and "
        "frequent late arrivals (10). No machine learning is involved, so every "
        "flag can be explained to the employee it concerns."
    )
    watchlist = risk_view[risk_view["Risk Category"].isin(["High", "Medium"])].sort_values(
        "Risk Score", ascending=False
    )
    if watchlist.empty:
        st.success("No employees in the current selection are flagged for intervention.")
    else:
        st.dataframe(
            watchlist[[
                "Employee ID", "Employee Name", "Department", "Manager",
                "Attendance Percentage", "Bradford Factor", "Bradford Band",
                "Risk Score", "Risk Category", "Risk Factors", "Recommended Action",
            ]],
            width='stretch', hide_index=True, height=320,
        )
        st.download_button(
            "Download watchlist as CSV",
            data=watchlist.to_csv(index=False).encode("utf-8"),
            file_name="hr_watchlist.csv",
            mime="text/csv",
        )

st.divider()

# ---------------------------------------------------------------------------
# Table view — the accessible alternative to reading values off the charts
# ---------------------------------------------------------------------------
st.subheader("Employee Summary Table")

# Recomputed from the filtered rows so the table always agrees with the charts
# above (the pre-built summary covers the whole period, ignoring the slicers).
table_df = filtered.groupby(
    ["Employee ID", "Employee Name", "Department", "Designation", "Manager"],
    as_index=False,
).agg(
    **{
        "Days Present": ("Is Present", "sum"),
        "Days Absent": ("Is Absent", "sum"),
        "Total Leaves": ("Is Leave", "sum"),
        "Late Arrival Count": ("Is Late", "sum"),
        "Overtime Total": ("Overtime Hours", "sum"),
        "Average Performance Rating": ("Performance Rating", "mean"),
        "Salary": ("Salary", "first"),
        "Total Days": ("Date", "count"),
    }
)

avg_hours_by_emp = (
    filtered[filtered["Working Hours"] > 0]
    .groupby("Employee ID")["Working Hours"].mean().rename("Average Working Hours")
)
table_df = table_df.merge(avg_hours_by_emp, on="Employee ID", how="left")

table_df["Attendance Percentage"] = (
    table_df["Days Present"] / table_df["Total Days"] * 100
).round(2)
table_df["Average Working Hours"] = table_df["Average Working Hours"].round(2)
table_df["Average Performance Rating"] = table_df["Average Performance Rating"].round(2)
table_df["Overtime Total"] = table_df["Overtime Total"].round(1)
table_df = table_df.sort_values("Attendance Percentage", ascending=False)

st.dataframe(
    table_df[[
        "Employee ID", "Employee Name", "Department", "Designation", "Manager",
        "Attendance Percentage", "Days Present", "Days Absent", "Total Leaves",
        "Late Arrival Count", "Average Working Hours", "Overtime Total",
        "Average Performance Rating", "Salary",
    ]],
    width='stretch',
    hide_index=True,
    height=400,
)

st.download_button(
    "Download this table as CSV",
    data=table_df.to_csv(index=False).encode("utf-8"),
    file_name="employee_summary_filtered.csv",
    mime="text/csv",
)

st.caption(
    "Employee Attendance Analysis and Performance Monitoring System — "
    "MBA Capstone Project. Data: Dataset/cleaned_attendance_data.xlsx"
)
