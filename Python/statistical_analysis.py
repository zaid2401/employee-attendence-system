"""
Employee Attendance Analysis and Performance Monitoring System
----------------------------------------------------------------
Script: statistical_analysis.py

Purpose:
    Provides the inferential-statistics layer required of an MBA research
    project. Where analysis.py describes *what* the data looks like, this
    script tests *whether observed differences are statistically
    significant* or merely the product of sampling variation.

    Five formal hypotheses are stated and tested at the 5% significance
    level (alpha = 0.05), with effect sizes reported alongside p-values
    so that statistical significance is not confused with practical
    (managerial) importance.

    Note on scope: these are classical inferential statistics
    (chi-square, ANOVA, t-test, Pearson correlation), NOT machine
    learning. Every result is a transparent, hand-checkable calculation.

Input:
    ../Dataset/cleaned_attendance_data.xlsx
    ../Dataset/employee_summary.xlsx

Output:
    ../Reports/Statistical_Analysis_Report.xlsx
    ../Images/12_correlation_heatmap.png

Run:
    python statistical_analysis.py
"""

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.multicomp import pairwise_tukeyhsd

CLEAN_PATH = "../Dataset/cleaned_attendance_data.xlsx"
SUMMARY_PATH = "../Dataset/employee_summary.xlsx"
OUTPUT_PATH = "../Reports/Statistical_Analysis_Report.xlsx"
IMAGES_DIR = "../Images"

ALPHA = 0.05  # 5% significance level, the convention in management research


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def decision(p_value: float) -> str:
    """Standard accept/reject wording used in MBA research reports."""
    if p_value < ALPHA:
        return "Reject H0 (statistically significant)"
    return "Fail to reject H0 (not statistically significant)"


def cramers_v(chi2: float, n: int, r: int, k: int) -> float:
    """Effect size for a chi-square test of independence.

    Interpretation (Cohen): 0.1 = small, 0.3 = medium, 0.5 = large.
    """
    return np.sqrt(chi2 / (n * min(r - 1, k - 1)))


def eta_squared(f_stat: float, df_between: int, df_within: int) -> float:
    """Effect size for one-way ANOVA: proportion of variance explained.

    Interpretation (Cohen): 0.01 = small, 0.06 = medium, 0.14 = large.
    """
    return (f_stat * df_between) / (f_stat * df_between + df_within)


def cohens_d(group_a: pd.Series, group_b: pd.Series) -> float:
    """Effect size for an independent-samples t-test (standardised mean difference).

    Interpretation (Cohen): 0.2 = small, 0.5 = medium, 0.8 = large.
    """
    n1, n2 = len(group_a), len(group_b)
    pooled_sd = np.sqrt(
        ((n1 - 1) * group_a.var(ddof=1) + (n2 - 1) * group_b.var(ddof=1)) / (n1 + n2 - 2)
    )
    return (group_a.mean() - group_b.mean()) / pooled_sd


def interpret_r(r: float) -> str:
    """Plain-English strength label for a correlation coefficient."""
    a = abs(r)
    if a < 0.20:
        strength = "very weak"
    elif a < 0.40:
        strength = "weak"
    elif a < 0.60:
        strength = "moderate"
    elif a < 0.80:
        strength = "strong"
    else:
        strength = "very strong"
    direction = "positive" if r > 0 else "negative"
    return f"{strength} {direction}"


# ---------------------------------------------------------------------------
# Descriptive statistics (precedes any inferential testing)
# ---------------------------------------------------------------------------

def descriptive_statistics(summary_df: pd.DataFrame) -> pd.DataFrame:
    """Full descriptive table: central tendency, dispersion, and shape.

    Skewness and kurtosis are included because they justify the choice of
    parametric tests later in the analysis.
    """
    print("\n[1] DESCRIPTIVE STATISTICS")
    variables = [
        "Attendance Percentage", "Average Working Hours", "Overtime Total",
        "Late Arrival Count", "Total Leaves", "Average Performance Rating", "Salary",
    ]

    rows = []
    for var in variables:
        series = summary_df[var].dropna()
        rows.append({
            "Variable": var,
            "N": len(series),
            "Mean": round(series.mean(), 2),
            "Median": round(series.median(), 2),
            "Std. Deviation": round(series.std(), 2),
            "Variance": round(series.var(), 2),
            "Minimum": round(series.min(), 2),
            "Maximum": round(series.max(), 2),
            "Skewness": round(stats.skew(series), 3),
            "Kurtosis": round(stats.kurtosis(series), 3),
        })

    desc = pd.DataFrame(rows)
    print(desc.to_string(index=False))
    return desc


def normality_checks(summary_df: pd.DataFrame) -> pd.DataFrame:
    """Shapiro-Wilk normality tests.

    Reported for methodological transparency. With n = 120 the Central
    Limit Theorem makes ANOVA and t-tests robust to moderate departures
    from normality, so parametric tests remain appropriate even where
    this test is significant.
    """
    print("\n[2] NORMALITY CHECKS (Shapiro-Wilk)")
    rows = []
    for var in ["Attendance Percentage", "Average Performance Rating", "Average Working Hours"]:
        series = summary_df[var].dropna()
        w_stat, p = stats.shapiro(series)
        rows.append({
            "Variable": var,
            "Shapiro-Wilk W": round(w_stat, 4),
            "p-value": round(p, 4),
            "Normally Distributed (alpha=0.05)": "Yes" if p > ALPHA else "No",
        })
    norm = pd.DataFrame(rows)
    print(norm.to_string(index=False))
    return norm


# ---------------------------------------------------------------------------
# Hypothesis 1 - Chi-Square Test of Independence
# ---------------------------------------------------------------------------

def hypothesis_1_department_attendance(df: pd.DataFrame):
    """H0: Attendance status is independent of department.
       H1: Attendance status is associated with department."""
    print("\n[3] HYPOTHESIS 1 - Chi-Square Test of Independence")
    print("    H0: Attendance status is independent of the department.")
    print("    H1: Attendance status is associated with the department.")

    contingency = pd.crosstab(df["Department"], df["Attendance Status"])
    chi2, p, dof, expected = stats.chi2_contingency(contingency)
    v = cramers_v(chi2, contingency.values.sum(), *contingency.shape)

    print(f"    Chi-square = {chi2:.4f} | df = {dof} | p = {p:.4f}")
    print(f"    Cramer's V = {v:.4f} | {decision(p)}")

    result = {
        "Hypothesis": "H1: Attendance status is associated with department",
        "Statistical Test": "Chi-Square Test of Independence",
        "Test Statistic": round(chi2, 4),
        "df": dof,
        "p-value": round(p, 4),
        "Effect Size": f"Cramer's V = {v:.4f}",
        "Decision": decision(p),
    }
    return result, contingency


# ---------------------------------------------------------------------------
# Hypothesis 2 - One-Way ANOVA
# ---------------------------------------------------------------------------

def hypothesis_2_performance_across_departments(summary_df: pd.DataFrame):
    """H0: Mean performance rating is equal across all departments.
       H1: At least one department differs in mean performance rating.

    Tested at employee level (not row level) to avoid pseudo-replication,
    since repeated daily records for the same employee are not independent
    observations.
    """
    print("\n[4] HYPOTHESIS 2 - One-Way ANOVA")
    print("    H0: Mean performance rating is equal across all departments.")
    print("    H1: At least one department differs in mean performance rating.")

    groups = [g["Average Performance Rating"].dropna().values
              for _, g in summary_df.groupby("Department")]

    # Levene's test checks the homogeneity-of-variance assumption of ANOVA
    levene_stat, levene_p = stats.levene(*groups)
    print(f"    Levene's test for equal variances: p = {levene_p:.4f} "
          f"({'assumption met' if levene_p > ALPHA else 'assumption violated'})")

    f_stat, p = stats.f_oneway(*groups)
    df_between = len(groups) - 1
    df_within = sum(len(g) for g in groups) - len(groups)
    eta_sq = eta_squared(f_stat, df_between, df_within)

    print(f"    F({df_between}, {df_within}) = {f_stat:.4f} | p = {p:.4f}")
    print(f"    Eta-squared = {eta_sq:.4f} | {decision(p)}")

    # Post-hoc Tukey HSD identifies *which* departments differ, but is only
    # meaningful once the omnibus ANOVA is significant.
    tukey_df = pd.DataFrame()
    if p < ALPHA:
        clean = summary_df.dropna(subset=["Average Performance Rating"])
        tukey = pairwise_tukeyhsd(
            endog=clean["Average Performance Rating"],
            groups=clean["Department"],
            alpha=ALPHA,
        )
        tukey_df = pd.DataFrame(tukey.summary().data[1:], columns=tukey.summary().data[0])
        print(f"    Post-hoc Tukey HSD: {(tukey_df['reject'] == True).sum()} "
              f"of {len(tukey_df)} department pairs differ significantly.")
    else:
        print("    Post-hoc test not required (omnibus ANOVA not significant).")

    result = {
        "Hypothesis": "H2: Performance rating differs across departments",
        "Statistical Test": "One-Way ANOVA",
        "Test Statistic": round(f_stat, 4),
        "df": f"{df_between}, {df_within}",
        "p-value": round(p, 4),
        "Effect Size": f"Eta-squared = {eta_sq:.4f}",
        "Decision": decision(p),
    }
    return result, tukey_df


# ---------------------------------------------------------------------------
# Hypothesis 3 - Pearson Correlation
# ---------------------------------------------------------------------------

def hypothesis_3_attendance_performance(summary_df: pd.DataFrame):
    """H0: No linear relationship between attendance % and performance rating.
       H1: A significant linear relationship exists."""
    print("\n[5] HYPOTHESIS 3 - Pearson Correlation")
    print("    H0: There is no relationship between attendance % and performance rating.")
    print("    H1: There is a significant relationship between attendance % and performance rating.")

    clean = summary_df.dropna(subset=["Attendance Percentage", "Average Performance Rating"])
    r, p = stats.pearsonr(clean["Attendance Percentage"], clean["Average Performance Rating"])
    r_squared = r ** 2

    print(f"    r = {r:.4f} | p = {p:.4f} | r-squared = {r_squared:.4f}")
    print(f"    Relationship is {interpret_r(r)}; attendance explains "
          f"{r_squared * 100:.1f}% of the variance in performance.")
    print(f"    {decision(p)}")

    result = {
        "Hypothesis": "H3: Attendance % is related to performance rating",
        "Statistical Test": "Pearson Correlation",
        "Test Statistic": round(r, 4),
        "df": len(clean) - 2,
        "p-value": round(p, 4),
        "Effect Size": f"r-squared = {r_squared:.4f} ({interpret_r(r)})",
        "Decision": decision(p),
    }
    return result


# ---------------------------------------------------------------------------
# Hypothesis 4 - Independent Samples t-Test
# ---------------------------------------------------------------------------

def hypothesis_4_punctuality_and_attendance(summary_df: pd.DataFrame):
    """H0: Punctual and habitually-late employees have equal attendance %.
       H1: Their attendance percentages differ significantly.

    Employees are split at the median late-arrival count, giving two
    balanced groups without imposing an arbitrary external threshold.
    """
    print("\n[6] HYPOTHESIS 4 - Independent Samples t-Test")
    print("    H0: Punctual and habitually-late employees have equal attendance %.")
    print("    H1: Attendance % differs between punctual and habitually-late employees.")

    median_late = summary_df["Late Arrival Count"].median()
    punctual = summary_df[summary_df["Late Arrival Count"] <= median_late]["Attendance Percentage"]
    frequently_late = summary_df[summary_df["Late Arrival Count"] > median_late]["Attendance Percentage"]

    # Welch's t-test does not assume equal variances, so it is the safer default
    t_stat, p = stats.ttest_ind(punctual, frequently_late, equal_var=False)
    d = cohens_d(punctual, frequently_late)

    print(f"    Punctual group (n={len(punctual)}): mean attendance = {punctual.mean():.2f}%")
    print(f"    Frequently-late group (n={len(frequently_late)}): mean attendance = {frequently_late.mean():.2f}%")
    print(f"    t = {t_stat:.4f} | p = {p:.4f} | Cohen's d = {d:.4f}")
    print(f"    {decision(p)}")

    result = {
        "Hypothesis": "H4: Attendance % differs by punctuality group",
        "Statistical Test": "Independent Samples t-Test (Welch)",
        "Test Statistic": round(t_stat, 4),
        "df": round(len(punctual) + len(frequently_late) - 2, 0),
        "p-value": round(p, 4),
        "Effect Size": f"Cohen's d = {d:.4f}",
        "Decision": decision(p),
    }
    return result


# ---------------------------------------------------------------------------
# Hypothesis 5 - Chi-Square: Designation vs Late Arrival
# ---------------------------------------------------------------------------

def hypothesis_5_designation_punctuality(df: pd.DataFrame):
    """H0: Late arrival is independent of designation level.
       H1: Late arrival is associated with designation level."""
    print("\n[7] HYPOTHESIS 5 - Chi-Square Test of Independence")
    print("    H0: Late arrival behaviour is independent of designation level.")
    print("    H1: Late arrival behaviour is associated with designation level.")

    present = df[df["Attendance Status"] == "Present"].copy()

    # Collapse many job titles into three interpretable seniority bands
    def seniority(designation: str) -> str:
        if "Manager" in designation or "Lead" in designation:
            return "Managerial"
        if "Senior" in designation:
            return "Senior"
        return "Junior/Executive"

    present["Seniority Level"] = present["Designation"].apply(seniority)
    contingency = pd.crosstab(present["Seniority Level"], present["Late Arrival"])
    chi2, p, dof, _ = stats.chi2_contingency(contingency)
    v = cramers_v(chi2, contingency.values.sum(), *contingency.shape)

    print(f"    Chi-square = {chi2:.4f} | df = {dof} | p = {p:.4f}")
    print(f"    Cramer's V = {v:.4f} | {decision(p)}")

    result = {
        "Hypothesis": "H5: Late arrival is associated with seniority level",
        "Statistical Test": "Chi-Square Test of Independence",
        "Test Statistic": round(chi2, 4),
        "df": dof,
        "p-value": round(p, 4),
        "Effect Size": f"Cramer's V = {v:.4f}",
        "Decision": decision(p),
    }
    return result, contingency


# ---------------------------------------------------------------------------
# Correlation matrix + heatmap
# ---------------------------------------------------------------------------

def correlation_matrix(summary_df: pd.DataFrame) -> pd.DataFrame:
    """Pearson correlation matrix across all key HR variables."""
    print("\n[8] CORRELATION MATRIX")
    variables = [
        "Attendance Percentage", "Average Working Hours", "Overtime Total",
        "Late Arrival Count", "Total Leaves", "Average Performance Rating", "Salary",
    ]
    corr = summary_df[variables].corr().round(3)
    print(corr.to_string())

    fig, ax = plt.subplots(figsize=(9, 7.5))
    im = ax.imshow(corr.values, cmap="RdBu_r", vmin=-1, vmax=1)

    ax.set_xticks(range(len(variables)))
    ax.set_yticks(range(len(variables)))
    ax.set_xticklabels(variables, rotation=45, ha="right", fontsize=9)
    ax.set_yticklabels(variables, fontsize=9)

    # Annotate each cell, flipping label colour on dark backgrounds for legibility
    for i in range(len(variables)):
        for j in range(len(variables)):
            value = corr.values[i, j]
            ax.text(j, i, f"{value:.2f}", ha="center", va="center",
                    color="white" if abs(value) > 0.55 else "black", fontsize=9)

    ax.set_title("Correlation Matrix of Key HR Variables", fontweight="bold", pad=15)
    fig.colorbar(im, ax=ax, shrink=0.8, label="Pearson r")
    fig.tight_layout()
    fig.savefig(f"{IMAGES_DIR}/12_correlation_heatmap.png", dpi=150)
    plt.close(fig)
    print(f"    saved {IMAGES_DIR}/12_correlation_heatmap.png")

    return corr.reset_index().rename(columns={"index": "Variable"})


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    print("=" * 75)
    print("INFERENTIAL STATISTICAL ANALYSIS - HYPOTHESIS TESTING")
    print(f"Significance level (alpha) = {ALPHA}")
    print("=" * 75)

    df = pd.read_excel(CLEAN_PATH)
    summary_df = pd.read_excel(SUMMARY_PATH, sheet_name="Employee Summary")

    desc = descriptive_statistics(summary_df)
    norm = normality_checks(summary_df)

    h1, contingency_1 = hypothesis_1_department_attendance(df)
    h2, tukey_df = hypothesis_2_performance_across_departments(summary_df)
    h3 = hypothesis_3_attendance_performance(summary_df)
    h4 = hypothesis_4_punctuality_and_attendance(summary_df)
    h5, contingency_5 = hypothesis_5_designation_punctuality(df)

    corr = correlation_matrix(summary_df)

    results_df = pd.DataFrame([h1, h2, h3, h4, h5])

    print("\n" + "=" * 75)
    print("HYPOTHESIS TESTING SUMMARY")
    print("=" * 75)
    print(results_df[["Hypothesis", "p-value", "Decision"]].to_string(index=False))

    with pd.ExcelWriter(OUTPUT_PATH, engine="openpyxl") as writer:
        results_df.to_excel(writer, index=False, sheet_name="Hypothesis Summary")
        desc.to_excel(writer, index=False, sheet_name="Descriptive Statistics")
        norm.to_excel(writer, index=False, sheet_name="Normality Tests")
        corr.to_excel(writer, index=False, sheet_name="Correlation Matrix")
        contingency_1.to_excel(writer, sheet_name="H1 Contingency Table")
        if not tukey_df.empty:
            tukey_df.to_excel(writer, index=False, sheet_name="H2 Tukey Post-Hoc")
        contingency_5.to_excel(writer, sheet_name="H5 Contingency Table")

    print(f"\nStatistical analysis report saved to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
