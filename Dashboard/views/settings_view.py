"""
Settings page: the company-specific assumptions behind every figure.

Exposing these in the UI is what makes the system deployable at more than
one organisation. A firm with a six-day week, annual salary figures or a
different overtime agreement changes the values here and the entire
analysis re-costs itself.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from app.config import AppConfig

from . import state


def render() -> None:
    st.title("Settings")
    st.caption(
        "Every business assumption used by the analysis. Changes are saved to "
        "config.json and applied immediately across all pages."
    )

    config = state.get_config()

    with st.form("settings_form"):
        # --------------------------------------------------------------
        st.markdown("### Organisation")
        c1, c2 = st.columns(2)
        company_name = c1.text_input("Company name", value=config.company_name)
        currency_symbol = c2.text_input("Currency symbol", value=config.currency_symbol,
                                        max_chars=3)

        # --------------------------------------------------------------
        st.markdown("### Working pattern")
        c1, c2 = st.columns(2)
        working_days = c1.number_input(
            "Working days per month", min_value=1, max_value=31,
            value=config.working_days_per_month,
            help="22 assumes a five-day week. Use 26 for six-day operations.",
        )
        standard_hours = c2.number_input(
            "Standard hours per day", min_value=1.0, max_value=24.0,
            value=float(config.standard_hours_per_day), step=0.5,
        )

        # --------------------------------------------------------------
        st.markdown("### Pay and overtime")
        c1, c2 = st.columns(2)
        salary_basis = c1.selectbox(
            "Salary basis", ["monthly", "annual"],
            index=0 if config.salary_basis == "monthly" else 1,
            help="How the Salary column should be read. Getting this wrong scales "
                 "every cost figure by twelve.",
        )
        overtime_multiplier = c2.number_input(
            "Overtime multiplier", min_value=1.0, max_value=5.0,
            value=float(config.overtime_multiplier), step=0.25,
            help="2.0 is the statutory rate under the Factories Act, 1948, Sec. 59 (India).",
        )

        # --------------------------------------------------------------
        st.markdown("### Bradford Factor thresholds")
        st.caption("Trigger points for each action band. Must increase left to right.")
        c1, c2, c3 = st.columns(3)
        bradford_concern = c1.number_input("Concern from", min_value=1, max_value=10_000,
                                           value=config.bradford_concern)
        bradford_serious = c2.number_input("Serious concern from", min_value=2, max_value=10_000,
                                           value=config.bradford_serious)
        bradford_critical = c3.number_input("Critical from", min_value=3, max_value=100_000,
                                            value=config.bradford_critical)

        # --------------------------------------------------------------
        st.markdown("### Performance scale")
        c1, c2 = st.columns(2)
        performance_max = c1.number_input(
            "Rating scale maximum", min_value=1.0, max_value=100.0,
            value=float(config.performance_scale_max), step=1.0,
        )
        performance_threshold = c2.number_input(
            "Flag performance below", min_value=0.0, max_value=99.0,
            value=float(config.performance_concern_threshold), step=0.5,
        )

        # --------------------------------------------------------------
        st.markdown("### Risk model weights")
        st.caption("Points awarded by each rule. These should total 100.")
        c1, c2, c3, c4, c5 = st.columns(5)
        weight_attendance = c1.number_input("Low attendance", 0, 100,
                                            config.risk_weight_low_attendance)
        weight_bradford = c2.number_input("High Bradford", 0, 100,
                                          config.risk_weight_bradford)
        weight_performance = c3.number_input("Low performance", 0, 100,
                                             config.risk_weight_performance)
        weight_overtime = c4.number_input("Excess overtime", 0, 100,
                                          config.risk_weight_overtime)
        weight_lateness = c5.number_input("Frequent lateness", 0, 100,
                                          config.risk_weight_lateness)

        running_total = (weight_attendance + weight_bradford + weight_performance
                         + weight_overtime + weight_lateness)
        if running_total != 100:
            st.warning(f"Weights currently total **{running_total}**, not 100. "
                       "Risk scores will not read as an out-of-100 figure.")

        c1, c2 = st.columns(2)
        risk_medium = c1.number_input("Medium risk from", 1, 99, config.risk_medium_threshold)
        risk_high = c2.number_input("High risk from", 2, 100, config.risk_high_threshold)

        # --------------------------------------------------------------
        st.markdown("### Statistics")
        alpha = st.selectbox(
            "Significance level (α)", [0.01, 0.05, 0.10],
            index=[0.01, 0.05, 0.10].index(config.alpha) if config.alpha in (0.01, 0.05, 0.10) else 1,
            help="0.05 is the convention in management research.",
        )

        # --------------------------------------------------------------
        st.markdown("### Intervention business case")
        c1, c2 = st.columns(2)
        target_improvement = c1.number_input(
            "Target attendance improvement (pp)", min_value=0.1, max_value=50.0,
            value=float(config.target_improvement_pp), step=0.5,
            help="Keep this conservative so the resulting ROI is defensible.",
        )
        programme_cost = c2.number_input(
            f"Programme cost per employee ({config.currency_symbol})",
            min_value=0.0, value=float(config.programme_cost_per_employee), step=100.0,
        )

        submitted = st.form_submit_button("💾 Save settings", type="primary")

    if submitted:
        candidate = AppConfig(
            company_name=company_name.strip() or "Your Organisation",
            currency_symbol=currency_symbol.strip() or "₹",
            working_days_per_month=int(working_days),
            standard_hours_per_day=float(standard_hours),
            salary_basis=salary_basis,
            overtime_multiplier=float(overtime_multiplier),
            bradford_concern=int(bradford_concern),
            bradford_serious=int(bradford_serious),
            bradford_critical=int(bradford_critical),
            performance_scale_max=float(performance_max),
            performance_concern_threshold=float(performance_threshold),
            risk_weight_low_attendance=int(weight_attendance),
            risk_weight_bradford=int(weight_bradford),
            risk_weight_performance=int(weight_performance),
            risk_weight_overtime=int(weight_overtime),
            risk_weight_lateness=int(weight_lateness),
            risk_medium_threshold=int(risk_medium),
            risk_high_threshold=int(risk_high),
            alpha=float(alpha),
            target_improvement_pp=float(target_improvement),
            programme_cost_per_employee=float(programme_cost),
        )

        problems = candidate.validate()
        # A weight total other than 100 is a warning, not a blocker -- some
        # organisations legitimately want a different scale.
        blocking = [p for p in problems if "total" not in p.lower()]

        if blocking:
            for problem in blocking:
                st.error(problem)
        else:
            for problem in problems:
                st.warning(problem)
            state.set_config(candidate)
            st.success("Settings saved and applied.")

    st.divider()

    st.markdown("### Current assumptions")
    st.dataframe(
        pd.DataFrame(state.get_config().assumptions_table(),
                     columns=["Assumption", "Value"]),
        width="stretch", hide_index=True,
    )

    if st.button("Reset to defaults"):
        state.set_config(AppConfig())
        st.success("Settings reset to defaults.")
        st.rerun()
