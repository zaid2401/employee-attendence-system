"""
Business Impact page: cost, Bradford Factor and the HR watchlist.

Attendance percentages tell HR what happened. This page tells the
executive committee what it cost and who needs a conversation — which is
the decision the system exists to support.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app import business

from . import state, theme


def render() -> None:
    st.title("Business Impact & Risk")

    loaded = state.require_data()
    if loaded is None:
        return

    df, _ = loaded
    config = state.get_config()

    with st.spinner("Calculating cost and risk…"):
        risk = state.risk_register(df, config)

    months = business.period_months(df)
    symbol = config.currency_symbol
    has_salary = risk["Salary"].notna().any()

    if not has_salary:
        st.warning(
            "This dataset has no **Salary** column, so financial impact cannot be "
            "calculated. Bradford Factor and risk scoring are unaffected and appear below.",
            icon="⚠️",
        )

    # ------------------------------------------------------------------
    # Headline financials
    # ------------------------------------------------------------------
    if has_salary:
        absence_cost = risk["Cost of Absenteeism"].sum()
        overtime_cost = risk["Overtime Cost"].sum()
        total_cost = risk["Total Cost Impact"].sum()
        annualised = risk["Annualised Cost Impact"].sum()

        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Cost of Absenteeism", theme.money(absence_cost, symbol),
                  help=f"Wages paid for non-productive days over {months:.1f} months.")
        c2.metric("Overtime Cost", theme.money(overtime_cost, symbol),
                  help=f"Charged at {config.overtime_multiplier:g}× the ordinary wage.")
        c3.metric("Total Impact", theme.money(total_cost, symbol),
                  help="Absence plus overtime for the period covered.")
        c4.metric("Annualised", theme.money(annualised, symbol),
                  help="Period figure scaled to twelve months.")

        # The headline insight, stated rather than left to be inferred.
        if total_cost > 0:
            overtime_share = overtime_cost / total_cost * 100
            absence_share = 100 - overtime_share
            dominant = "Overtime" if overtime_share > absence_share else "Absenteeism"
            ratio = (max(overtime_share, absence_share)
                     / max(min(overtime_share, absence_share), 0.01))

            st.info(
                f"**{dominant} is the dominant cost driver — "
                f"{max(overtime_share, absence_share):.1f}% of total impact, roughly "
                f"{ratio:.1f}× the other.** "
                + ("Overtime is commonly treated as commitment while absence is "
                   "disciplined, so this ratio often inverts where management "
                   "attention is actually directed."
                   if dominant == "Overtime" else
                   "Absence exceeds overtime here, which is the less common pattern."),
                icon="💡",
            )

        st.divider()

    # ------------------------------------------------------------------
    # Bradford and cost by department
    # ------------------------------------------------------------------
    left, right = st.columns(2)

    with left:
        st.markdown("**Bradford Factor bands**")
        st.caption(
            "Bradford Factor = S² × D, where S is the number of separate absence "
            "spells and D is total days absent. Squaring the spell count penalises "
            "frequent short absences far more heavily than one long absence, because "
            "scattered unplanned days are harder to schedule around."
        )

        order = ["Acceptable", "Concern", "Serious Concern", "Critical"]
        counts = (risk["Bradford Band"].value_counts()
                  .reindex(order).fillna(0).astype(int))
        st.plotly_chart(
            theme.bar_chart(
                counts.index, counts.values, value_fmt="{:,.0f}",
                y_title="Employees",
                colors=[theme.BRADFORD_COLOURS[b] for b in counts.index],
            ),
            width="stretch",
        )

        above_trigger = int((risk["Bradford Factor"] >= config.bradford_serious).sum())
        st.caption(
            f"**{above_trigger} of {len(risk)} employees** exceed the formal-warning "
            f"threshold of {config.bradford_serious}."
        )

    with right:
        if has_salary:
            st.markdown("**Cost impact by department**")
            st.caption(
                "Absence cost is wages paid for days that produced no output; "
                "overtime cost is a direct cash outflow at the premium rate."
            )
            by_department = (risk.groupby("Department")[["Cost of Absenteeism", "Overtime Cost"]]
                             .sum().sort_values("Overtime Cost", ascending=False))
            st.plotly_chart(
                theme.grouped_bar(
                    by_department.index,
                    {"Absence": by_department["Cost of Absenteeism"],
                     "Overtime": by_department["Overtime Cost"]},
                    y_title=f"Cost ({symbol})",
                ),
                width="stretch",
            )
        else:
            st.markdown("**Absence days by department**")
            by_department = (risk.groupby("Department")["Days Absent"]
                             .sum().sort_values(ascending=False))
            st.plotly_chart(
                theme.bar_chart(by_department.index, by_department.values,
                                color=theme.WARNING, value_fmt="{:,.0f}",
                                y_title="Days absent"),
                width="stretch",
            )

    # ------------------------------------------------------------------
    # Department table
    # ------------------------------------------------------------------
    if has_salary:
        st.markdown("**Department cost summary**")
        st.dataframe(business.department_cost_summary(risk),
                     width="stretch", hide_index=True)

    st.divider()

    # ------------------------------------------------------------------
    # Risk model
    # ------------------------------------------------------------------
    st.markdown("### Employee risk profiling")

    distribution = risk["Risk Category"].value_counts().reindex(
        ["Low", "Medium", "High"]).fillna(0).astype(int)

    c1, c2, c3 = st.columns(3)
    c1.metric("Low risk", f"{distribution['Low']:,}")
    c2.metric("Medium risk", f"{distribution['Medium']:,}")
    c3.metric("High risk", f"{distribution['High']:,}",
              help="Flagged for priority managerial attention.")

    with st.expander("How the risk score works"):
        st.markdown(
            "Each employee is scored out of 100 by five additive rules. Thresholds "
            "are **this organisation's own quartiles**, not absolute numbers, so the "
            "model self-calibrates to whatever workforce it is applied to."
        )
        st.dataframe(pd.DataFrame([
            {"Rule": "Low attendance (bottom quartile)",
             "Points": config.risk_weight_low_attendance,
             "Rationale": "Primary absence indicator"},
            {"Rule": f"Bradford Factor ≥ {config.bradford_serious}",
             "Points": config.risk_weight_bradford,
             "Rationale": "Disruptive absence pattern, not just volume"},
            {"Rule": f"Performance below {config.performance_concern_threshold:g}",
             "Points": config.risk_weight_performance,
             "Rationale": "Performance concern"},
            {"Rule": "Overtime in top quartile",
             "Points": config.risk_weight_overtime,
             "Rationale": "Burnout risk (Job Demands–Resources model)"},
            {"Rule": "Late arrivals in top quartile",
             "Points": config.risk_weight_lateness,
             "Rationale": "Early withdrawal signal"},
        ]), width="stretch", hide_index=True)
        st.caption(
            "Scoring is rule-based by design, not by limitation. Any employee "
            "flagged can be shown precisely which rules fired — a property that "
            "matters when a decision affects someone's livelihood and may be "
            "contested. Weights are editable on the Settings page."
        )

    # ------------------------------------------------------------------
    # Watchlist
    # ------------------------------------------------------------------
    st.markdown("### HR watchlist")

    register = business.register_view(risk)
    categories = st.multiselect(
        "Show risk categories", ["High", "Medium", "Low"], default=["High", "Medium"],
    )
    watchlist = register[register["Risk Category"].isin(categories)]

    if watchlist.empty:
        st.success("No employees in the selected categories.")
    else:
        st.caption(
            f"{len(watchlist)} employee(s). Sorted by risk score; the **Risk Factors** "
            "column states exactly which rules fired for each person."
        )
        st.dataframe(watchlist, width="stretch", hide_index=True, height=420)

        st.download_button(
            "Download watchlist (CSV)",
            data=watchlist.to_csv(index=False).encode("utf-8"),
            file_name="hr_watchlist.csv",
            mime="text/csv",
        )

    st.caption(
        "⚠️ Risk flags are a prompt for a supportive conversation, never an automatic "
        "sanction. The Bradford Factor in particular can penalise employees with "
        "chronic intermittent health conditions, so human judgement must stay in the loop."
    )

    # ------------------------------------------------------------------
    # Business case
    # ------------------------------------------------------------------
    if has_salary:
        st.divider()
        st.markdown("### Intervention business case")
        st.caption(
            f"Models a **{config.target_improvement_pp:.1f} percentage-point** attendance "
            f"improvement at {theme.money(config.programme_cost_per_employee, symbol)} "
            "per employee. Both figures are editable on the Settings page."
        )
        st.dataframe(
            business.intervention_business_case(risk, config, months),
            width="stretch", hide_index=True,
        )
        st.caption(
            "This is a projection, not a measured result. A pilot with treatment and "
            "control departments would be needed for causal evidence."
        )
