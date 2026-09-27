"""
Test suite for the HR attendance analysis package.

These tests exist because the Bradford Factor and cost calculations drive
decisions about individual employees and real money. A formula that is
merely plausible is not good enough; it has to be demonstrably correct
against figures worked out by hand.

Run:
    python -m pytest tests -v
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app import business, cleaning, metrics, schema, statistics, validation
from app.config import AppConfig


# ----------------------------------------------------------------------
# Fixtures
# ----------------------------------------------------------------------

@pytest.fixture
def config() -> AppConfig:
    return AppConfig()


def make_frame(rows: list[dict]) -> pd.DataFrame:
    """Builds a raw frame with all schema columns, filling gaps sensibly."""
    frame = pd.DataFrame(rows)
    for column in schema.COLUMN_NAMES:
        if column not in frame.columns:
            frame[column] = np.nan
    return frame[list(schema.COLUMN_NAMES)]


def attendance_pattern(employee: str, statuses: list[str],
                       salary: float = 22000) -> pd.DataFrame:
    """One employee, consecutive business days, following the given statuses."""
    dates = pd.bdate_range("2026-01-05", periods=len(statuses))
    return make_frame([
        {
            "Employee ID": employee,
            "Employee Name": f"Person {employee}",
            "Department": "Ops",
            "Designation": "Executive",
            "Manager": "Boss",
            "Date": date,
            "Attendance Status": status,
            "Working Hours": 8.0 if status == "Present" else 0.0,
            "Late Arrival": "No",
            "Overtime Hours": 0.0,
            "Leave Type": "Not Applicable",
            "Performance Rating": 4 if status == "Present" else np.nan,
            "Salary": salary,
        }
        for date, status in zip(dates, statuses)
    ])


# ======================================================================
# Bradford Factor -- the formula that triggers formal warnings
# ======================================================================

class TestBradfordFactor:

    def test_spell_counting_single_block(self):
        """Three consecutive absent days are one spell, not three."""
        assert business.count_absence_spells(np.array([0, 1, 1, 1, 0])) == 1

    def test_spell_counting_scattered(self):
        """Three separated absences are three spells."""
        assert business.count_absence_spells(np.array([1, 0, 1, 0, 1])) == 3

    def test_spell_counting_leading_absence(self):
        """A record that opens with an absence still counts that spell."""
        assert business.count_absence_spells(np.array([1, 1, 0, 1])) == 2

    def test_spell_counting_no_absence(self):
        assert business.count_absence_spells(np.array([0, 0, 0])) == 0

    def test_scattered_absence_scores_far_higher(self, config):
        """The defining property: S squared x D punishes frequency, not volume.

        Ten single-day absences score 10^2 x 10 = 1000.
        One ten-day block scores 1^2 x 10 = 10.
        Identical total days, hundredfold difference.
        """
        scattered = ["Absent", "Present"] * 10          # 10 spells, 10 days
        block = ["Absent"] * 10 + ["Present"] * 10      # 1 spell, 10 days

        raw = pd.concat([
            attendance_pattern("SCATTER", scattered),
            attendance_pattern("BLOCK", block),
        ])
        clean_df, _ = cleaning.clean(raw)
        result = business.bradford_factor(clean_df, config).set_index("Employee ID")

        assert result.loc["SCATTER", "Days Absent (D)"] == 10
        assert result.loc["BLOCK", "Days Absent (D)"] == 10
        assert result.loc["SCATTER", "Bradford Factor"] == 1000
        assert result.loc["BLOCK", "Bradford Factor"] == 10

    def test_band_assignment(self, config):
        """An employee on the threshold lands in the expected band."""
        # 5 separate single-day absences: 5^2 x 5 = 125 -> Serious Concern
        statuses = ["Absent", "Present"] * 5
        clean_df, _ = cleaning.clean(attendance_pattern("E1", statuses))
        result = business.bradford_factor(clean_df, config)

        assert result.iloc[0]["Bradford Factor"] == 125
        assert result.iloc[0]["Bradford Band"] == "Serious Concern"

    def test_perfect_attendance_scores_zero(self, config):
        clean_df, _ = cleaning.clean(attendance_pattern("E1", ["Present"] * 10))
        result = business.bradford_factor(clean_df, config)

        assert result.iloc[0]["Bradford Factor"] == 0
        assert result.iloc[0]["Bradford Band"] == "Acceptable"


# ======================================================================
# Cost model -- these numbers reach a finance committee
# ======================================================================

class TestCostModel:

    def test_daily_wage_monthly_basis(self, config):
        """22000 per month over 22 working days is exactly 1000 per day."""
        assert config.daily_wage(22000) == pytest.approx(1000.0)

    def test_hourly_wage(self, config):
        """1000 per day over an 8-hour shift is 125 per hour."""
        assert config.hourly_wage(22000) == pytest.approx(125.0)

    def test_annual_salary_basis_divides_by_twelve(self):
        """Misreading annual salary as monthly would overstate cost twelvefold."""
        monthly = AppConfig(salary_basis="monthly")
        annual = AppConfig(salary_basis="annual")

        assert annual.daily_wage(264000) == pytest.approx(monthly.daily_wage(22000))

    def test_absence_cost_is_days_times_daily_wage(self, config):
        # 4 absences out of 8 days, salary 22000 -> daily wage 1000 -> 4000
        statuses = ["Absent", "Present"] * 4
        clean_df, _ = cleaning.clean(attendance_pattern("E1", statuses, salary=22000))
        summary = metrics.employee_summary(clean_df)
        costed = business.cost_impact(summary, config, period_months=1.0)

        assert costed.iloc[0]["Days Absent"] == 4
        assert costed.iloc[0]["Cost of Absenteeism"] == pytest.approx(4000.0)

    def test_overtime_uses_statutory_multiplier(self, config):
        """Overtime is charged at twice the ordinary rate, per the Factories Act."""
        raw = attendance_pattern("E1", ["Present"] * 5, salary=22000)
        raw["Overtime Hours"] = 2.0          # 10 hours total
        clean_df, _ = cleaning.clean(raw)
        summary = metrics.employee_summary(clean_df)
        costed = business.cost_impact(summary, config, period_months=1.0)

        # 10 hours x 125/hour x 2.0 = 2500
        assert costed.iloc[0]["Overtime Cost"] == pytest.approx(2500.0)

    def test_missing_salary_yields_unknown_not_zero(self, config):
        """A missing salary must not silently become a zero cost."""
        raw = attendance_pattern("E1", ["Absent", "Present"] * 3)
        raw["Salary"] = np.nan
        clean_df, _ = cleaning.clean(raw)
        summary = metrics.employee_summary(clean_df)
        costed = business.cost_impact(summary, config, period_months=1.0)

        assert pd.isna(costed.iloc[0]["Cost of Absenteeism"])

    def test_annualisation_scales_by_period(self, config):
        """A six-month figure doubles when annualised."""
        statuses = ["Absent", "Present"] * 4
        clean_df, _ = cleaning.clean(attendance_pattern("E1", statuses))
        summary = metrics.employee_summary(clean_df)
        costed = business.cost_impact(summary, config, period_months=6.0)

        assert (costed.iloc[0]["Annualised Cost Impact"]
                == pytest.approx(costed.iloc[0]["Total Cost Impact"] * 2))


# ======================================================================
# Cleaning
# ======================================================================

class TestCleaning:

    def test_removes_duplicate_employee_date(self):
        """An employee cannot hold two statuses on one day."""
        raw = attendance_pattern("E1", ["Present"] * 3)
        raw = pd.concat([raw, raw.iloc[[0]]])           # duplicate the first row

        clean_df, report = cleaning.clean(raw)

        assert report.duplicates_removed == 1
        assert len(clean_df) == 3

    def test_drops_unparseable_dates(self):
        raw = attendance_pattern("E1", ["Present"] * 3)
        # Cast to object first: pandas 3 refuses to put a string into a
        # datetime64 column, but a real upload arrives as text anyway.
        raw["Date"] = raw["Date"].astype(object)
        raw.loc[raw.index[1], "Date"] = "not a date"

        clean_df, report = cleaning.clean(raw)

        assert report.invalid_dates_dropped == 1
        assert len(clean_df) == 2

    def test_drops_invalid_status(self):
        raw = attendance_pattern("E1", ["Present", "Present", "Present"])
        raw.loc[raw.index[0], "Attendance Status"] = "Banana"

        clean_df, report = cleaning.clean(raw)

        assert report.invalid_status_dropped == 1

    def test_imputes_hours_with_employee_median(self):
        """A gap is filled from the employee's own pattern, not a global mean."""
        raw = attendance_pattern("E1", ["Present"] * 5)
        raw["Working Hours"] = [9.0, 9.0, np.nan, 9.0, 9.0]

        clean_df, report = cleaning.clean(raw)

        assert report.hours_imputed == 1
        assert clean_df["Working Hours"].tolist() == [9.0] * 5

    def test_performance_is_null_on_absent_days(self):
        """Not applicable is different from missing, and must not be invented."""
        clean_df, _ = cleaning.clean(attendance_pattern("E1", ["Present", "Absent"]))

        absent_row = clean_df[clean_df["Attendance Status"] == "Absent"]
        assert absent_row["Performance Rating"].isna().all()

    def test_non_present_days_have_zero_hours(self):
        clean_df, _ = cleaning.clean(attendance_pattern("E1", ["Present", "Absent", "Leave"]))

        non_present = clean_df[clean_df["Attendance Status"] != "Present"]
        assert (non_present["Working Hours"] == 0).all()

    def test_creates_missing_optional_columns(self):
        """A minimal three-column file must still flow through the pipeline."""
        minimal = pd.DataFrame({
            "Employee ID": ["E1", "E1"],
            "Department": ["Ops", "Ops"],
            "Date": pd.to_datetime(["2026-01-05", "2026-01-06"]),
            "Attendance Status": ["Present", "Absent"],
        })

        clean_df, report = cleaning.clean(minimal)

        assert len(clean_df) == 2
        assert "Salary" in clean_df.columns
        assert "Performance Rating" in report.columns_added

    def test_clips_impossible_hours(self):
        raw = attendance_pattern("E1", ["Present"] * 2)
        raw.loc[raw.index[0], "Working Hours"] = 99.0

        clean_df, report = cleaning.clean(raw)

        assert report.values_clipped == 1
        assert clean_df["Working Hours"].max() <= 24


# ======================================================================
# Schema normalisation -- what makes real exports loadable
# ======================================================================

class TestSchemaNormalisation:

    @pytest.mark.parametrize("header,expected", [
        ("emp_id", "Employee ID"),
        ("Employee Code", "Employee ID"),
        ("DEPT", "Department"),
        ("attendance date", "Date"),
        ("status", "Attendance Status"),
        ("hours worked", "Working Hours"),
        ("OT", "Overtime Hours"),
    ])
    def test_header_aliases(self, header, expected):
        frame = pd.DataFrame({header: [1]})
        renamed, mapping = schema.normalise_headers(frame)

        assert expected in renamed.columns
        assert mapping[header] == expected

    @pytest.mark.parametrize("value,expected", [
        ("P", "Present"), ("present", "Present"), ("1", "Present"), ("WFH", "Present"),
        ("A", "Absent"), ("absent", "Absent"), ("0", "Absent"),
        ("L", "Leave"), ("on leave", "Leave"),
    ])
    def test_status_aliases(self, value, expected):
        assert schema.normalise_status(pd.Series([value])).iloc[0] == expected

    @pytest.mark.parametrize("value,expected", [
        ("Y", "Yes"), ("TRUE", "Yes"), ("1", "Yes"),
        ("N", "No"), ("false", "No"), ("on time", "No"), (None, "No"),
    ])
    def test_late_aliases(self, value, expected):
        assert schema.normalise_late(pd.Series([value])).iloc[0] == expected


# ======================================================================
# Validation
# ======================================================================

class TestValidation:

    def test_rejects_file_missing_required_column(self):
        frame = pd.DataFrame({"Employee ID": ["E1"], "Date": ["2026-01-05"]})
        _, report = validation.validate(frame)

        assert not report.is_valid
        assert "Attendance Status" in report.missing_required

    def test_accepts_minimal_valid_file(self):
        frame = pd.DataFrame({
            "Employee ID": ["E1"] * 10,
            "Department": ["Ops"] * 10,
            "Date": pd.bdate_range("2026-01-05", periods=10),
            "Attendance Status": ["Present"] * 10,
        })
        _, report = validation.validate(frame)

        assert report.is_valid

    def test_flags_absent_salary_as_no_costing(self):
        frame = pd.DataFrame({
            "Employee ID": ["E1"] * 5,
            "Department": ["Ops"] * 5,
            "Date": pd.bdate_range("2026-01-05", periods=5),
            "Attendance Status": ["Present"] * 5,
        })
        _, report = validation.validate(frame)

        assert report.can_cost is False

    def test_empty_file_is_rejected(self):
        _, report = validation.validate(pd.DataFrame())
        assert not report.is_valid


# ======================================================================
# Metrics
# ======================================================================

class TestMetrics:

    def test_attendance_percentage(self):
        """6 present out of 10 days is exactly 60%."""
        statuses = ["Present"] * 6 + ["Absent"] * 4
        clean_df, _ = cleaning.clean(attendance_pattern("E1", statuses))
        summary = metrics.employee_summary(clean_df)

        assert summary.iloc[0]["Attendance Percentage"] == pytest.approx(60.0)
        assert summary.iloc[0]["Days Present"] == 6
        assert summary.iloc[0]["Days Absent"] == 4

    def test_average_hours_ignores_zero_days(self):
        """Absent days must not drag down the average of hours actually worked."""
        raw = attendance_pattern("E1", ["Present", "Present", "Absent"])
        raw["Working Hours"] = [8.0, 10.0, 0.0]

        clean_df, _ = cleaning.clean(raw)
        summary = metrics.employee_summary(clean_df)

        assert summary.iloc[0]["Average Working Hours"] == pytest.approx(9.0)


# ======================================================================
# Statistics -- must refuse rather than mislead
# ======================================================================

class TestStatistics:

    def test_skips_anova_with_one_department(self, config):
        clean_df, _ = cleaning.clean(attendance_pattern("E1", ["Present"] * 10))
        summary = metrics.employee_summary(clean_df)

        result = statistics.h2_performance_by_department(summary, config)

        assert result.skipped
        assert "department" in result.skip_reason.lower()

    def test_skips_correlation_on_tiny_sample(self, config):
        clean_df, _ = cleaning.clean(attendance_pattern("E1", ["Present"] * 5))
        summary = metrics.employee_summary(clean_df)

        result = statistics.h3_attendance_performance(summary, config)

        assert result.skipped

    def test_all_tests_run_without_raising_on_minimal_data(self, config):
        """The battery must degrade gracefully, never crash the page."""
        clean_df, _ = cleaning.clean(attendance_pattern("E1", ["Present", "Absent"]))
        summary = metrics.employee_summary(clean_df)

        results = statistics.run_all_tests(clean_df, summary, config)

        assert len(results) == 5
        assert all(isinstance(r, statistics.TestResult) for r in results)

    @pytest.mark.parametrize("v,expected", [
        (0.05, "negligible"), (0.20, "small"), (0.35, "medium"), (0.60, "large"),
    ])
    def test_cramers_v_magnitude_labels(self, v, expected):
        assert statistics.magnitude_v(v) == expected

    def test_cramers_v_formula(self):
        """Hand-checked: sqrt(100 / (1000 x 1)) = 0.3162"""
        assert statistics.cramers_v(100, 1000, 2, 2) == pytest.approx(0.3162, abs=1e-4)

    def test_cohens_d_zero_for_identical_groups(self):
        a = pd.Series([1.0, 2.0, 3.0, 4.0])
        assert statistics.cohens_d(a, a.copy()) == pytest.approx(0.0)


# ======================================================================
# Configuration
# ======================================================================

class TestConfig:

    def test_defaults_are_valid(self):
        assert AppConfig().validate() == []

    def test_risk_weights_total_one_hundred(self):
        assert AppConfig().risk_weight_total == 100

    def test_rejects_impossible_working_days(self):
        problems = AppConfig(working_days_per_month=40).validate()
        assert any("working days" in p.lower() for p in problems)

    def test_rejects_out_of_order_bradford_bands(self):
        problems = AppConfig(bradford_concern=500, bradford_serious=100).validate()
        assert any("bradford" in p.lower() for p in problems)

    def test_round_trips_through_json(self, tmp_path):
        original = AppConfig(company_name="Acme Ltd", working_days_per_month=26)
        path = tmp_path / "config.json"
        original.save(path)

        assert AppConfig.load(path).company_name == "Acme Ltd"
        assert AppConfig.load(path).working_days_per_month == 26

    def test_unknown_keys_are_ignored(self, tmp_path):
        """A config written by an older version must still load."""
        path = tmp_path / "config.json"
        path.write_text('{"company_name": "Acme", "obsolete_setting": 42}')

        assert AppConfig.load(path).company_name == "Acme"


# ======================================================================
# Persistence
# ======================================================================

class TestDatabase:

    def test_save_and_load_round_trip(self, tmp_path):
        from app import database

        db = tmp_path / "test.db"
        clean_df, _ = cleaning.clean(attendance_pattern("E1", ["Present", "Absent"] * 5))

        dataset_id = database.save_dataset(clean_df, "Test", "test.xlsx", path=db)
        restored = database.load_dataset(dataset_id, path=db)

        assert len(restored) == len(clean_df)
        assert set(restored["Employee ID"]) == set(clean_df["Employee ID"])

    def test_delete_removes_records(self, tmp_path):
        from app import database

        db = tmp_path / "test.db"
        clean_df, _ = cleaning.clean(attendance_pattern("E1", ["Present"] * 5))

        dataset_id = database.save_dataset(clean_df, "Test", path=db)
        database.delete_dataset(dataset_id, path=db)

        assert database.load_dataset(dataset_id, path=db).empty
        assert database.list_datasets(path=db).empty


# ======================================================================
# Risk scoring
# ======================================================================

class TestRiskScoring:

    def test_flags_are_explainable(self, config):
        """Every flagged employee must carry the reasons that triggered it."""
        frames = [
            attendance_pattern(f"E{i}", (["Present"] * 9 + ["Absent"]))
            for i in range(1, 9)
        ]
        # One clearly poor attender
        frames.append(attendance_pattern("BAD", ["Absent", "Present"] * 5))

        clean_df, _ = cleaning.clean(pd.concat(frames))
        summary = metrics.employee_summary(clean_df)
        risk = business.build_risk_register(clean_df, summary, config)

        flagged = risk[risk["Risk Score"] > 0]
        assert not flagged.empty
        assert (flagged["Risk Factors"] != "None").all()

    def test_perfect_employee_scores_zero(self, config):
        frames = [attendance_pattern(f"E{i}", ["Present"] * 10) for i in range(1, 6)]
        clean_df, _ = cleaning.clean(pd.concat(frames))
        summary = metrics.employee_summary(clean_df)
        risk = business.build_risk_register(clean_df, summary, config)

        assert (risk["Risk Score"] == 0).all()
        assert (risk["Risk Category"] == "Low").all()


# ======================================================================
# Demo data generator
# ======================================================================

class TestGenerator:

    def _settings(self, **overrides):
        from datetime import date
        from app import generator

        defaults = dict(num_employees=12, start_date=date(2026, 1, 1),
                        end_date=date(2026, 3, 31), seed=42)
        defaults.update(overrides)
        return generator.GeneratorSettings(**defaults)

    def test_generates_expected_columns(self):
        from app import generator, schema

        raw = generator.generate(self._settings(inject_quality_issues=False))
        assert list(raw.columns) == list(schema.COLUMN_NAMES)

    def test_row_count_matches_employees_times_working_days(self):
        from app import generator

        settings = self._settings(inject_quality_issues=False)
        raw = generator.generate(settings)

        assert len(raw) == settings.num_employees * len(settings.working_days)

    def test_same_seed_reproduces_dataset(self):
        """A demonstration must be exactly repeatable."""
        from app import generator

        first = generator.generate(self._settings())
        second = generator.generate(self._settings())

        pd.testing.assert_frame_equal(first, second)

    def test_different_seed_changes_dataset(self):
        from app import generator

        first = generator.generate(self._settings(seed=1))
        second = generator.generate(self._settings(seed=2))

        assert not first.equals(second)

    def test_weekends_are_excluded(self):
        from app import generator

        raw = generator.generate(self._settings(inject_quality_issues=False))
        assert (pd.to_datetime(raw["Date"]).dt.dayofweek < 5).all()

    def test_quality_issues_create_gaps_and_duplicates(self):
        from app import generator

        clean_run = generator.generate(self._settings(inject_quality_issues=False))
        messy_run = generator.generate(self._settings(inject_quality_issues=True))

        assert len(messy_run) > len(clean_run)
        assert messy_run["Working Hours"].isna().sum() > 0

    def test_output_survives_the_real_pipeline(self):
        """Generated data must pass the same validation a real upload does."""
        from app import generator

        raw = generator.generate(self._settings())
        validated, report = validation.validate(raw)

        assert report.is_valid

        clean_df, clean_report = cleaning.clean(validated)
        assert clean_report.duplicates_removed > 0        # injected duplicates found
        assert not clean_df.empty

    def test_attendance_lands_in_a_realistic_band(self):
        from app import generator

        raw = generator.generate(self._settings(num_employees=60))
        clean_df, _ = cleaning.clean(raw)
        attendance = clean_df["Is Present"].mean() * 100

        assert 80 <= attendance <= 99, f"attendance {attendance:.1f}% is unrealistic"

    def test_rejects_invalid_settings(self):
        from datetime import date
        from app import generator

        bad = generator.GeneratorSettings(start_date=date(2026, 6, 1),
                                          end_date=date(2026, 1, 1))
        assert bad.validate()

        with pytest.raises(ValueError):
            generator.generate(bad)


class TestMonthlySegregation:

    def test_splits_into_one_frame_per_month(self):
        from datetime import date
        from app import generator

        raw = generator.generate(generator.GeneratorSettings(
            num_employees=8, start_date=date(2026, 1, 1),
            end_date=date(2026, 3, 31), inject_quality_issues=False))

        chunks = generator.split_by_month(raw)

        assert len(chunks) == 3
        assert [period for period, _, _ in chunks] == ["2026-01", "2026-02", "2026-03"]

    def test_split_preserves_every_row(self):
        """Segregation must not lose or duplicate records."""
        from datetime import date
        from app import generator

        raw = generator.generate(generator.GeneratorSettings(
            num_employees=8, start_date=date(2026, 1, 1),
            end_date=date(2026, 3, 31), inject_quality_issues=False))

        chunks = generator.split_by_month(raw)
        assert sum(len(frame) for _, _, frame in chunks) == len(raw)

    def test_each_chunk_contains_only_its_own_month(self):
        from datetime import date
        from app import generator

        raw = generator.generate(generator.GeneratorSettings(
            num_employees=6, start_date=date(2026, 1, 1),
            end_date=date(2026, 2, 28), inject_quality_issues=False))

        for period, _, frame in generator.split_by_month(raw):
            months = pd.to_datetime(frame["Date"]).dt.to_period("M").astype(str)
            assert set(months) == {period}

    def test_labels_are_human_readable(self):
        from datetime import date
        from app import generator

        raw = generator.generate(generator.GeneratorSettings(
            num_employees=4, start_date=date(2026, 1, 1),
            end_date=date(2026, 1, 31), inject_quality_issues=False))

        _, label, _ = generator.split_by_month(raw)[0]
        assert label == "January 2026"

    def test_monthly_chunks_each_run_the_full_pipeline(self):
        """Each month must stand alone as a usable dataset."""
        from datetime import date
        from app import generator

        raw = generator.generate(generator.GeneratorSettings(
            num_employees=20, start_date=date(2026, 1, 1), end_date=date(2026, 2, 28)))

        for _, label, frame in generator.split_by_month(raw):
            validated, report = validation.validate(frame)
            assert report.is_valid, f"{label} failed validation"

            clean_df, _ = cleaning.clean(validated)
            summary = metrics.employee_summary(clean_df)
            assert not summary.empty

    def test_empty_frame_yields_no_chunks(self):
        from app import generator

        assert generator.split_by_month(pd.DataFrame()) == []

    def test_seasonality_creates_month_to_month_variation(self):
        """Without variation the monthly trend chart has nothing to show."""
        from datetime import date
        from app import generator

        raw = generator.generate(generator.GeneratorSettings(
            num_employees=80, start_date=date(2026, 1, 1), end_date=date(2026, 12, 31),
            apply_seasonality=True, inject_quality_issues=False))

        clean_df, _ = cleaning.clean(raw)
        by_month = clean_df.groupby("Month")["Is Present"].mean() * 100

        assert by_month.max() - by_month.min() > 1.0


# ======================================================================
# Display numbering after deletion
# ======================================================================

class TestHistoryNumbering:
    """Deleting a dataset must leave no gap in the numbering users see,
    while the underlying primary keys stay permanent and are never reused."""

    def _seed_three(self, db):
        from app import database

        ids = []
        for name in ("First", "Second", "Third"):
            clean_df, _ = cleaning.clean(attendance_pattern(f"E{name}", ["Present"] * 5))
            ids.append(database.save_dataset(clean_df, name, path=db))
        return ids

    def test_positions_are_sequential_before_deletion(self, tmp_path):
        from app import database

        db = tmp_path / "test.db"
        self._seed_three(db)

        assert database.history_view(path=db)["#"].tolist() == [1, 2, 3]

    def test_positions_close_the_gap_after_deletion(self, tmp_path):
        from app import database

        db = tmp_path / "test.db"
        first_id, second_id, third_id = self._seed_three(db)

        database.delete_dataset(second_id, path=db)
        history = database.history_view(path=db)

        # No gap on screen
        assert history["#"].tolist() == [1, 2]
        assert history["Dataset"].tolist() == ["Third", "First"]

    def test_primary_keys_are_not_renumbered(self, tmp_path):
        """The surviving rows must keep their original ids.

        Renumbering would make a saved reference to one dataset silently
        resolve to a different one after an unrelated delete.
        """
        from app import database

        db = tmp_path / "test.db"
        first_id, second_id, third_id = self._seed_three(db)

        database.delete_dataset(second_id, path=db)
        remaining = set(database.list_datasets(path=db)["id"].astype(int))

        assert remaining == {first_id, third_id}

    def test_ids_are_never_reused_by_a_later_insert(self, tmp_path):
        """A new dataset must not inherit a deleted dataset's id."""
        from app import database

        db = tmp_path / "test.db"
        _, second_id, third_id = self._seed_three(db)
        database.delete_dataset(third_id, path=db)

        clean_df, _ = cleaning.clean(attendance_pattern("ENEW", ["Present"] * 5))
        new_id = database.save_dataset(clean_df, "Fourth", path=db)

        assert new_id != third_id
        assert new_id > third_id

    def test_labels_use_position_not_id(self, tmp_path):
        from app import database

        db = tmp_path / "test.db"
        first_id, second_id, third_id = self._seed_three(db)
        database.delete_dataset(second_id, path=db)

        labels = database.dataset_labels(path=db)

        assert labels[third_id].startswith("1.")
        assert labels[first_id].startswith("2.")

    def test_empty_history_has_position_column(self, tmp_path):
        from app import database

        assert "#" in database.history_view(path=tmp_path / "empty.db").columns


# ======================================================================
# Filter relevance
# ======================================================================

class TestUsableFilters:
    """A filter earns its place only if it can change what is on screen."""

    @staticmethod
    def _usable_filters():
        dashboard = PROJECT_ROOT / "Dashboard"
        if str(dashboard) not in sys.path:
            sys.path.insert(0, str(dashboard))
        from views.state import usable_filters
        return usable_filters

    @staticmethod
    def _frame(rows: int = 12, months: int = 1, managers_per_dept: int = 1):
        """Builds a cleaned frame with controllable filter cardinality."""
        end = "2026-01-31" if months == 1 else "2026-03-31"
        dates = pd.bdate_range("2026-01-01", end)

        records = []
        for index in range(rows):
            department = f"Dept{index % 3}"
            manager = (f"Mgr{index % 3}" if managers_per_dept == 1
                       else f"Mgr{index % (3 * managers_per_dept)}")
            for date_value in dates:
                records.append({
                    "Employee ID": f"E{index:03d}",
                    "Employee Name": f"Person {index}",
                    "Department": department,
                    "Designation": f"Role{index % 4}",
                    "Manager": manager,
                    "Date": date_value,
                    "Attendance Status": "Present",
                    "Working Hours": 8.0,
                    "Late Arrival": "No",
                    "Overtime Hours": 0.0,
                    "Leave Type": "Not Applicable",
                    "Performance Rating": 4,
                    "Salary": 40000,
                })

        clean_df, _ = cleaning.clean(pd.DataFrame(records))
        return clean_df

    def test_month_hidden_on_single_month_dataset(self):
        usable_filters = self._usable_filters()
        shown, skipped = usable_filters(self._frame(months=1))

        assert "Month" not in [label for label, _, _ in shown]
        assert any(label == "Month" for label, _ in skipped)

    def test_month_shown_on_multi_month_dataset(self):
        """The filter must come back by itself when the data supports it."""
        usable_filters = self._usable_filters()
        shown, _ = usable_filters(self._frame(months=3))

        assert "Month" in [label for label, _, _ in shown]

    def test_manager_hidden_when_one_to_one_with_department(self):
        usable_filters = self._usable_filters()
        shown, skipped = usable_filters(self._frame(managers_per_dept=1))

        assert "Manager" not in [label for label, _, _ in shown]
        reason = dict(skipped)["Manager"]
        assert "department" in reason.lower()

    def test_manager_shown_when_departments_have_several_managers(self):
        usable_filters = self._usable_filters()
        shown, _ = usable_filters(self._frame(rows=18, managers_per_dept=2))

        assert "Manager" in [label for label, _, _ in shown]

    def test_department_always_survives_when_it_varies(self):
        usable_filters = self._usable_filters()
        shown, _ = usable_filters(self._frame())

        assert "Department" in [label for label, _, _ in shown]

    def test_every_skipped_filter_carries_a_reason(self):
        """A hidden control must be explainable, not silently missing."""
        usable_filters = self._usable_filters()
        _, skipped = usable_filters(self._frame(months=1))

        assert skipped
        assert all(reason.strip() for _, reason in skipped)


# ======================================================================
# Decision-oriented findings
# ======================================================================

class TestKeyFindings:
    """Every finding must carry an action; anything unactionable is cut."""

    @staticmethod
    def _dataset(employees: int = 60, months: int = 6):
        from datetime import date
        from app import generator

        end = date(2026, months, 28)
        raw = generator.generate(generator.GeneratorSettings(
            num_employees=employees, start_date=date(2026, 1, 1), end_date=end))
        clean_df, _ = cleaning.clean(raw)
        return clean_df, metrics.employee_summary(clean_df)

    def test_every_finding_has_an_action(self, config):
        clean_df, summary = self._dataset()
        findings = statistics.key_findings(clean_df, summary, config)

        assert findings
        for finding in findings:
            assert finding.headline.strip()
            assert finding.metric.strip()
            assert finding.action.strip(), f"{finding.headline} has no action"

    def test_findings_do_not_crash_on_minimal_data(self, config):
        clean_df, _ = cleaning.clean(attendance_pattern("E1", ["Present", "Absent"]))
        summary = metrics.employee_summary(clean_df)

        assert isinstance(statistics.key_findings(clean_df, summary, config), list)

    def test_attendance_performance_finding_reports_shared_variance(self, config):
        clean_df, summary = self._dataset()
        findings = statistics.key_findings(clean_df, summary, config)

        match = [f for f in findings if "predictor of performance" in f.headline]
        assert match
        assert "%" in match[0].metric


class TestNotableCorrelations:
    """The correlation list must exclude arithmetic artefacts and noise."""

    @staticmethod
    def _summary(employees: int = 60):
        from datetime import date
        from app import generator

        raw = generator.generate(generator.GeneratorSettings(
            num_employees=employees, start_date=date(2026, 1, 1),
            end_date=date(2026, 6, 30)))
        clean_df, _ = cleaning.clean(raw)
        return metrics.employee_summary(clean_df)

    def test_excludes_attendance_versus_leaves(self):
        """Leave days are non-present days, so the pair is arithmetic."""
        notable = statistics.notable_correlations(self._summary())

        for relationship in notable["Relationship"]:
            pair = set(relationship.split(" vs "))
            assert pair != {"Attendance Percentage", "Total Leaves"}

    def test_only_returns_pairs_above_threshold(self):
        notable = statistics.notable_correlations(self._summary(), minimum=0.4)
        assert (notable["r"].abs() >= 0.4).all()

    def test_sorted_by_strength(self):
        notable = statistics.notable_correlations(self._summary())
        magnitudes = notable["r"].abs().tolist()
        assert magnitudes == sorted(magnitudes, reverse=True)

    def test_returns_empty_frame_not_error_on_tiny_data(self):
        clean_df, _ = cleaning.clean(attendance_pattern("E1", ["Present"] * 5))
        summary = metrics.employee_summary(clean_df)

        assert statistics.notable_correlations(summary).empty


class TestDescriptiveShapeToggle:
    """Skewness and kurtosis belong in the report, not the dashboard."""

    @staticmethod
    def _summary():
        frames = [attendance_pattern(f"E{i}", ["Present"] * 10) for i in range(1, 12)]
        clean_df, _ = cleaning.clean(pd.concat(frames))
        return metrics.employee_summary(clean_df)

    def test_shape_columns_present_by_default(self):
        table = statistics.descriptive_statistics(self._summary())
        assert "Skewness" in table.columns

    def test_shape_columns_can_be_suppressed(self):
        table = statistics.descriptive_statistics(self._summary(), include_shape=False)
        assert "Skewness" not in table.columns
        assert "Kurtosis" not in table.columns
        assert "Median" in table.columns
