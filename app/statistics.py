"""
Descriptive statistics and inferential hypothesis testing.

These are classical statistics -- chi-square, ANOVA, t-test, Pearson
correlation -- not machine learning. Every result is a transparent
calculation that can be checked by hand.

Two principles govern this module.

First, **effect sizes accompany every p-value**. With tens of thousands of
daily records a significance test has enormous power and will flag
associations far too small to act on. Cramer's V, eta-squared and Cohen's
d are what separate "real" from "worth doing something about".

Second, **tests refuse to run rather than mislead**. Real uploads may have
one department, or five employees, or no performance ratings. In those
cases the test returns a "not applicable" result explaining why, instead
of producing a number that looks authoritative and means nothing.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy import stats

from .config import AppConfig

MIN_GROUP_SIZE = 3          # below this a group mean is not meaningful
MIN_SAMPLE = 8              # below this no test is reported


@dataclass
class TestResult:
    """One hypothesis test, in a form that renders directly to a table."""

    key: str
    hypothesis: str
    null_hypothesis: str
    test_name: str
    statistic: float | None = None
    dof: str = ""
    p_value: float | None = None
    effect_size: str = ""
    effect_magnitude: str = ""
    decision: str = ""
    interpretation: str = ""
    skipped: bool = False
    skip_reason: str = ""
    detail: dict = field(default_factory=dict)

    def as_row(self) -> dict:
        if self.skipped:
            return {
                "Hypothesis": self.hypothesis,
                "Test": self.test_name,
                "Statistic": "-",
                "df": "-",
                "p-value": "-",
                "Effect size": "-",
                "Decision": f"Not tested - {self.skip_reason}",
            }
        return {
            "Hypothesis": self.hypothesis,
            "Test": self.test_name,
            "Statistic": f"{self.statistic:.4f}",
            "df": self.dof,
            "p-value": f"{self.p_value:.4f}",
            "Effect size": self.effect_size,
            "Decision": self.decision,
        }


# ----------------------------------------------------------------------
# Effect sizes and helpers
# ----------------------------------------------------------------------

def decide(p_value: float, alpha: float) -> str:
    return ("Reject H0 (significant)" if p_value < alpha
            else "Fail to reject H0 (not significant)")


def cramers_v(chi2: float, n: int, rows: int, cols: int) -> float:
    denominator = n * max(min(rows - 1, cols - 1), 1)
    return float(np.sqrt(chi2 / denominator)) if denominator else 0.0


def eta_squared(f_stat: float, df_between: int, df_within: int) -> float:
    denominator = f_stat * df_between + df_within
    return float((f_stat * df_between) / denominator) if denominator else 0.0


def cohens_d(a: pd.Series, b: pd.Series) -> float:
    n1, n2 = len(a), len(b)
    if n1 < 2 or n2 < 2:
        return float("nan")
    pooled = np.sqrt(((n1 - 1) * a.var(ddof=1) + (n2 - 1) * b.var(ddof=1)) / (n1 + n2 - 2))
    return float((a.mean() - b.mean()) / pooled) if pooled else float("nan")


def magnitude_v(v: float) -> str:
    return "negligible" if v < 0.10 else "small" if v < 0.30 else "medium" if v < 0.50 else "large"


def magnitude_eta(eta: float) -> str:
    return "small" if eta < 0.06 else "medium" if eta < 0.14 else "large"


def magnitude_d(d: float) -> str:
    d = abs(d)
    return "negligible" if d < 0.20 else "small" if d < 0.50 else "medium" if d < 0.80 else "large"


def interpret_r(r: float) -> str:
    a = abs(r)
    strength = ("very weak" if a < 0.20 else "weak" if a < 0.40 else
                "moderate" if a < 0.60 else "strong" if a < 0.80 else "very strong")
    return f"{strength} {'positive' if r > 0 else 'negative'}"


# ----------------------------------------------------------------------
# Descriptives
# ----------------------------------------------------------------------

DESCRIPTIVE_VARIABLES = [
    "Attendance Percentage", "Average Working Hours", "Overtime Total",
    "Late Arrival Count", "Total Leaves", "Average Performance Rating", "Salary",
]


def descriptive_statistics(summary: pd.DataFrame,
                           include_shape: bool = True) -> pd.DataFrame:
    """Central tendency, dispersion and, optionally, distribution shape.

    Skewness and kurtosis justify the choice of parametric tests, which
    matters in a written report. They drive no managerial decision, so the
    dashboard requests them off and shows the plain spread instead.
    """
    rows = []
    for variable in DESCRIPTIVE_VARIABLES:
        if variable not in summary.columns:
            continue
        series = pd.to_numeric(summary[variable], errors="coerce").dropna()
        if series.empty:
            continue

        row = {
            "Variable": variable,
            "N": len(series),
            "Mean": round(series.mean(), 2),
            "Median": round(series.median(), 2),
            "Std. Deviation": round(series.std(), 2),
            "Minimum": round(series.min(), 2),
            "Maximum": round(series.max(), 2),
        }
        if include_shape:
            row["Skewness"] = (round(float(stats.skew(series)), 3)
                               if len(series) > 2 else np.nan)
            row["Kurtosis"] = (round(float(stats.kurtosis(series)), 3)
                               if len(series) > 3 else np.nan)
        rows.append(row)

    return pd.DataFrame(rows)


# Pairs whose correlation is arithmetic rather than behavioural. Leave days
# are by definition non-present days, so attendance and leave must move
# together. Reporting such a pair as a finding is a category error.
MECHANICAL_PAIRS: set[frozenset] = {
    frozenset({"Attendance Percentage", "Total Leaves"}),
    frozenset({"Attendance Percentage", "Days Absent"}),
    frozenset({"Attendance Percentage", "Absenteeism Rate %"}),
    frozenset({"Days Absent", "Absenteeism Rate %"}),
}


def notable_correlations(summary: pd.DataFrame, minimum: float = 0.25) -> pd.DataFrame:
    """The relationships worth a manager's attention, strongest first.

    A full correlation matrix of seven variables has twenty-one pairs, most
    of them noise near zero and at least one an arithmetic artefact. Ranking
    the few that clear a meaningful threshold, and excluding the mechanical
    ones outright, turns a wall of numbers into a short readable list.
    """
    available = [v for v in DESCRIPTIVE_VARIABLES if v in summary.columns]
    numeric = summary[available].apply(pd.to_numeric, errors="coerce")
    numeric = numeric.loc[:, numeric.notna().sum() > 2]

    rows = []
    columns = list(numeric.columns)

    for i, first in enumerate(columns):
        for second in columns[i + 1:]:
            if frozenset({first, second}) in MECHANICAL_PAIRS:
                continue

            pair = numeric[[first, second]].dropna()
            if len(pair) < MIN_SAMPLE or pair[first].nunique() < 2 or pair[second].nunique() < 2:
                continue

            r, p = stats.pearsonr(pair[first], pair[second])
            if abs(r) < minimum:
                continue

            rows.append({
                # Plain "vs" rather than an arrow glyph: this string is also
                # printed to Windows consoles, which cannot encode it.
                "Relationship": f"{first} vs {second}",
                "r": round(float(r), 3),
                "Strength": interpret_r(float(r)),
                "Shared variance": f"{r ** 2 * 100:.0f}%",
                "p-value": round(float(p), 4),
                "_abs": abs(float(r)),
            })

    if not rows:
        return pd.DataFrame(columns=["Relationship", "r", "Strength",
                                     "Shared variance", "p-value"])

    frame = pd.DataFrame(rows).sort_values("_abs", ascending=False)
    return frame.drop(columns="_abs").reset_index(drop=True)


def normality_tests(summary: pd.DataFrame, config: AppConfig) -> pd.DataFrame:
    """Shapiro-Wilk tests, reported for methodological transparency.

    At n above roughly 30 the Central Limit Theorem makes ANOVA and t-tests
    robust to moderate non-normality, so a significant result here does not
    by itself invalidate the parametric tests that follow.
    """
    rows = []
    for variable in ["Attendance Percentage", "Average Performance Rating",
                     "Average Working Hours"]:
        if variable not in summary.columns:
            continue
        series = pd.to_numeric(summary[variable], errors="coerce").dropna()
        if len(series) < MIN_SAMPLE:
            continue
        w_stat, p = stats.shapiro(series)
        rows.append({
            "Variable": variable,
            "Shapiro-Wilk W": round(float(w_stat), 4),
            "p-value": round(float(p), 4),
            "Normal at alpha": "Yes" if p > config.alpha else "No",
        })
    return pd.DataFrame(rows)


def correlation_matrix(summary: pd.DataFrame) -> pd.DataFrame:
    """Pearson correlations across the key HR variables."""
    available = [v for v in DESCRIPTIVE_VARIABLES if v in summary.columns]
    numeric = summary[available].apply(pd.to_numeric, errors="coerce")
    numeric = numeric.loc[:, numeric.notna().sum() > 1]
    return numeric.corr().round(3)


# ----------------------------------------------------------------------
# Hypothesis tests
# ----------------------------------------------------------------------

def h1_attendance_by_department(df: pd.DataFrame, config: AppConfig) -> TestResult:
    result = TestResult(
        key="H1",
        hypothesis="H1: Attendance status is associated with department",
        null_hypothesis="Attendance status is independent of department.",
        test_name="Chi-Square Test of Independence",
    )

    contingency = pd.crosstab(df["Department"], df["Attendance Status"])
    if contingency.shape[0] < 2 or contingency.shape[1] < 2:
        result.skipped = True
        result.skip_reason = "needs at least 2 departments and 2 attendance statuses"
        return result

    chi2, p, dof, _ = stats.chi2_contingency(contingency)
    v = cramers_v(chi2, int(contingency.to_numpy().sum()), *contingency.shape)

    result.statistic = float(chi2)
    result.dof = str(dof)
    result.p_value = float(p)
    result.effect_magnitude = magnitude_v(v)
    result.effect_size = f"Cramer's V = {v:.4f} ({result.effect_magnitude})"
    result.decision = decide(p, config.alpha)
    result.detail["contingency"] = contingency

    if p < config.alpha and v < 0.10:
        result.interpretation = (
            "Statistically significant but the effect size is negligible. With a large "
            "number of daily records the test detects associations far too small to act "
            "on, so this does not justify differentiated departmental policy."
        )
    elif p < config.alpha:
        result.interpretation = (
            f"A {result.effect_magnitude} association between department and attendance, "
            "which is large enough to merit managerial attention."
        )
    else:
        result.interpretation = "Attendance behaviour does not differ significantly by department."
    return result


def h2_performance_by_department(summary: pd.DataFrame, config: AppConfig) -> TestResult:
    result = TestResult(
        key="H2",
        hypothesis="H2: Performance rating differs across departments",
        null_hypothesis="Mean performance rating is equal across all departments.",
        test_name="One-Way ANOVA",
    )

    data = summary.dropna(subset=["Average Performance Rating"])
    groups = [g["Average Performance Rating"].to_numpy()
              for _, g in data.groupby("Department") if len(g) >= MIN_GROUP_SIZE]

    if len(groups) < 2:
        result.skipped = True
        result.skip_reason = f"needs at least 2 departments with {MIN_GROUP_SIZE}+ employees"
        return result

    levene_p = float(stats.levene(*groups)[1])
    f_stat, p = stats.f_oneway(*groups)
    df_between = len(groups) - 1
    df_within = sum(len(g) for g in groups) - len(groups)
    eta = eta_squared(float(f_stat), df_between, df_within)

    result.statistic = float(f_stat)
    result.dof = f"{df_between}, {df_within}"
    result.p_value = float(p)
    result.effect_magnitude = magnitude_eta(eta)
    result.effect_size = f"Eta-squared = {eta:.4f} ({result.effect_magnitude})"
    result.decision = decide(p, config.alpha)
    result.detail["levene_p"] = levene_p
    result.detail["variance_assumption"] = (
        "met" if levene_p > config.alpha else "violated"
    )

    # Post-hoc only makes sense once the omnibus test is significant.
    if p < config.alpha:
        try:
            from statsmodels.stats.multicomp import pairwise_tukeyhsd
            eligible = data.groupby("Department").filter(lambda g: len(g) >= MIN_GROUP_SIZE)
            tukey = pairwise_tukeyhsd(
                endog=eligible["Average Performance Rating"],
                groups=eligible["Department"],
                alpha=config.alpha,
            )
            result.detail["tukey"] = pd.DataFrame(
                tukey.summary().data[1:], columns=tukey.summary().data[0]
            )
        except Exception:                      # noqa: BLE001 - post-hoc is optional
            pass
        result.interpretation = (
            "At least one department differs significantly in mean performance. "
            "See the post-hoc comparison for which pairs drive the difference."
        )
    else:
        result.interpretation = (
            "Performance is distributed evenly across departments, suggesting appraisal "
            "standards are applied consistently. Performance intervention should therefore "
            "target individuals rather than units. Note that failing to reject the null is "
            "not proof that no difference exists."
        )
    return result


def h3_attendance_performance(summary: pd.DataFrame, config: AppConfig) -> TestResult:
    result = TestResult(
        key="H3",
        hypothesis="H3: Attendance percentage is related to performance rating",
        null_hypothesis="There is no relationship between attendance and performance.",
        test_name="Pearson Correlation",
    )

    data = summary.dropna(subset=["Attendance Percentage", "Average Performance Rating"])
    if len(data) < MIN_SAMPLE:
        result.skipped = True
        result.skip_reason = f"needs at least {MIN_SAMPLE} employees with performance data"
        return result
    if data["Average Performance Rating"].nunique() < 2:
        result.skipped = True
        result.skip_reason = "performance ratings show no variation"
        return result

    r, p = stats.pearsonr(data["Attendance Percentage"], data["Average Performance Rating"])
    r_squared = float(r) ** 2

    result.statistic = float(r)
    result.dof = str(len(data) - 2)
    result.p_value = float(p)
    result.effect_magnitude = interpret_r(float(r))
    result.effect_size = f"r-squared = {r_squared:.4f} ({result.effect_magnitude})"
    result.decision = decide(p, config.alpha)
    result.detail["r_squared"] = r_squared

    result.interpretation = (
        f"Attendance explains {r_squared * 100:.1f}% of the variance in performance, "
        f"leaving {100 - r_squared * 100:.1f}% explained by factors attendance does not "
        "capture. Attendance is therefore a weak proxy for performance and should not "
        "substitute for performance measurement. No causal direction is implied."
    )
    return result


def h4_punctuality_attendance(summary: pd.DataFrame, config: AppConfig) -> TestResult:
    result = TestResult(
        key="H4",
        hypothesis="H4: Attendance differs between punctual and habitually late employees",
        null_hypothesis="Punctual and habitually late employees have equal attendance.",
        test_name="Independent Samples t-Test (Welch)",
    )

    median_late = summary["Late Arrival Count"].median()
    punctual = summary.loc[summary["Late Arrival Count"] <= median_late, "Attendance Percentage"]
    late = summary.loc[summary["Late Arrival Count"] > median_late, "Attendance Percentage"]

    if len(punctual) < MIN_GROUP_SIZE or len(late) < MIN_GROUP_SIZE:
        result.skipped = True
        result.skip_reason = "not enough variation in late-arrival counts to split the workforce"
        return result

    t_stat, p = stats.ttest_ind(punctual, late, equal_var=False)
    d = cohens_d(punctual, late)

    result.statistic = float(t_stat)
    result.dof = str(len(punctual) + len(late) - 2)
    result.p_value = float(p)
    result.effect_magnitude = magnitude_d(d)
    result.effect_size = f"Cohen's d = {d:.4f} ({result.effect_magnitude})"
    result.decision = decide(p, config.alpha)
    result.detail.update({
        "punctual_n": len(punctual), "punctual_mean": float(punctual.mean()),
        "late_n": len(late), "late_mean": float(late.mean()),
    })

    difference = float(punctual.mean() - late.mean())
    if p < config.alpha:
        result.interpretation = (
            f"Punctual employees attend {difference:.2f} percentage points more than "
            "habitually late employees. Lateness and absence appear to be related "
            "expressions of withdrawal, which makes habitual lateness a usable early "
            "warning indicator."
        )
    else:
        result.interpretation = "Punctuality and attendance are not significantly related here."
    return result


def h5_lateness_by_seniority(df: pd.DataFrame, config: AppConfig) -> TestResult:
    result = TestResult(
        key="H5",
        hypothesis="H5: Late arrival is associated with seniority level",
        null_hypothesis="Late arrival behaviour is independent of seniority level.",
        test_name="Chi-Square Test of Independence",
    )

    present = df[df["Attendance Status"] == "Present"].copy()
    if present.empty:
        result.skipped = True
        result.skip_reason = "no present-day records"
        return result

    def seniority(designation: str) -> str:
        text = str(designation)
        if any(word in text for word in ("Manager", "Lead", "Head", "Director", "Chief")):
            return "Managerial"
        if "Senior" in text or "Sr" in text:
            return "Senior"
        return "Junior/Executive"

    present["Seniority Level"] = present["Designation"].apply(seniority)
    contingency = pd.crosstab(present["Seniority Level"], present["Late Arrival"])

    if contingency.shape[0] < 2 or contingency.shape[1] < 2:
        result.skipped = True
        result.skip_reason = "needs at least 2 seniority levels and both late/on-time records"
        return result

    chi2, p, dof, _ = stats.chi2_contingency(contingency)
    v = cramers_v(chi2, int(contingency.to_numpy().sum()), *contingency.shape)

    result.statistic = float(chi2)
    result.dof = str(dof)
    result.p_value = float(p)
    result.effect_magnitude = magnitude_v(v)
    result.effect_size = f"Cramer's V = {v:.4f} ({result.effect_magnitude})"
    result.decision = decide(p, config.alpha)
    result.detail["contingency"] = contingency

    result.interpretation = (
        "Punctuality varies by seniority level."
        if p < config.alpha else
        "Punctuality does not vary by hierarchical level, so any punctuality initiative "
        "should be applied organisation-wide rather than targeted at junior grades."
    )
    return result


def run_all_tests(clean_df: pd.DataFrame, summary: pd.DataFrame,
                  config: AppConfig) -> list[TestResult]:
    """Runs the full hypothesis battery, skipping what the data cannot support."""
    return [
        h1_attendance_by_department(clean_df, config),
        h2_performance_by_department(summary, config),
        h3_attendance_performance(summary, config),
        h4_punctuality_attendance(summary, config),
        h5_lateness_by_seniority(clean_df, config),
    ]


def results_frame(results: list[TestResult]) -> pd.DataFrame:
    return pd.DataFrame([r.as_row() for r in results])


# ----------------------------------------------------------------------
# Decision-oriented findings
# ----------------------------------------------------------------------

@dataclass
class Finding:
    """One conclusion expressed as a decision rather than a test result.

    A p-value tells a manager nothing on its own. What they need is the
    number, what it means in plain words, and what to do about it.
    """

    headline: str
    metric: str
    meaning: str
    action: str
    tone: str = "neutral"        # "good" | "warning" | "neutral"
    basis: str = ""              # the underlying statistic, for the curious


def key_findings(clean_df: pd.DataFrame, summary: pd.DataFrame,
                 config: AppConfig) -> list[Finding]:
    """The handful of conclusions that should change what management does.

    Deliberately short. Every item here has an action attached; anything
    that could not be turned into one was left out, because a finding
    nobody can act on is decoration.
    """
    findings: list[Finding] = []

    # --- Should attendance count towards appraisal? -------------------
    attendance_performance = h3_attendance_performance(summary, config)
    if not attendance_performance.skipped:
        r = attendance_performance.statistic
        shared = r ** 2 * 100
        findings.append(Finding(
            headline="Attendance is a weak predictor of performance",
            metric=f"{shared:.0f}% of performance variance explained",
            meaning=(
                f"Attendance and performance move together only loosely "
                f"(r = {r:.2f}). The other {100 - shared:.0f}% comes from skill, "
                "role, management and motivation — things attendance cannot see."
            ),
            action=(
                "Cap attendance at roughly 10–15% of the appraisal score. "
                "Rewarding it as though it were performance acts on about "
                "one-eighth of the relevant information."
            ),
            tone="warning" if shared < 25 else "neutral",
            basis=f"Pearson r = {r:.3f}, p = {attendance_performance.p_value:.4f}, "
                  f"n = {len(summary)}",
        ))

    # --- Is lateness a better signal than absence? --------------------
    if {"Late Arrival Count", "Average Performance Rating"} <= set(summary.columns):
        pair = summary[["Late Arrival Count", "Average Performance Rating"]].dropna()
        if len(pair) >= MIN_SAMPLE and pair["Late Arrival Count"].nunique() > 1:
            r_late, p_late = stats.pearsonr(pair["Late Arrival Count"],
                                            pair["Average Performance Rating"])
            stronger = (not attendance_performance.skipped
                        and abs(r_late) > abs(attendance_performance.statistic))
            if abs(r_late) >= 0.2:
                findings.append(Finding(
                    headline=("Lateness carries more signal than absence"
                              if stronger else "Lateness tracks performance"),
                    metric=f"r = {r_late:.2f}",
                    meaning=(
                        "Employees who arrive late more often tend to be rated "
                        "lower" + (", and this link is stronger than the one "
                                   "between attendance and performance."
                                   if stronger else ".")
                    ),
                    action=(
                        "Track punctuality as a standing metric, not an "
                        "administrative footnote. It is cheap to measure, visible "
                        "daily, and surfaces problems before absence does."
                    ),
                    tone="warning",
                    basis=f"Pearson r = {r_late:.3f}, p = {p_late:.4f}",
                ))

    # --- Do departments actually differ enough to matter? -------------
    by_department = clean_df.groupby("Department")["Is Present"].mean() * 100
    if len(by_department) >= 2:
        spread = float(by_department.max() - by_department.min())
        department_test = h1_attendance_by_department(clean_df, config)
        trivial = (not department_test.skipped
                   and department_test.effect_magnitude == "negligible")

        findings.append(Finding(
            headline=("Departments differ too little to justify separate policy"
                      if spread < 5 else "Attendance varies meaningfully by department"),
            metric=f"{spread:.1f} percentage point spread",
            meaning=(
                f"Best is {by_department.idxmax()} at {by_department.max():.1f}%, "
                f"weakest is {by_department.idxmin()} at {by_department.min():.1f}%."
                + (" A statistical test flags this as significant, but the effect "
                   "size is negligible — with this many records, significance is "
                   "almost guaranteed and means little." if trivial else "")
            ),
            action=(
                "Do not differentiate attendance policy by department. Target "
                "the individuals on the watchlist instead."
                if spread < 5 else
                f"Investigate {by_department.idxmin()} specifically before "
                "applying any organisation-wide change."
            ),
            tone="good" if spread < 5 else "warning",
            basis=(f"Chi-square p = {department_test.p_value:.4f}, "
                   f"{department_test.effect_size}"
                   if not department_test.skipped else "descriptive spread"),
        ))

    # --- Is underperformance concentrated in any unit? ----------------
    performance_test = h2_performance_by_department(summary, config)
    if not performance_test.skipped:
        differs = performance_test.p_value < config.alpha
        findings.append(Finding(
            headline=("Performance differs between departments" if differs else
                      "Performance is consistent across departments"),
            metric=("significant difference found" if differs else
                    "no significant difference"),
            meaning=(
                "At least one department is rated differently from the others."
                if differs else
                "No department is a systematic centre of excellence or of "
                "underperformance, which suggests appraisal standards are being "
                "applied consistently."
            ),
            action=(
                "Review the outlying department's targets and management before "
                "acting on individuals." if differs else
                "Direct performance conversations at individuals rather than at "
                "teams — there is no unit-level problem to fix."
            ),
            tone="warning" if differs else "good",
            basis=f"ANOVA F = {performance_test.statistic:.2f}, "
                  f"p = {performance_test.p_value:.4f}",
        ))

    return findings
