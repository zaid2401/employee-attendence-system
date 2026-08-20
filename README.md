# 📊 Employee Attendance Analysis and Performance Monitoring System

An end-to-end **HR Analytics** project that turns raw daily attendance logs into
statistically tested findings and rupee-denominated management decisions —
attendance analysis, hypothesis testing, financial impact modelling, employee
risk profiling, and an interactive dashboard. Built entirely in Python.

Developed as an **MBA Capstone Project**.

---

## The Central Finding

> The organisation was measuring the wrong thing.
>
> Absenteeism gets the managerial attention. But once both are costed,
> **overtime accounts for 83.7% of the financial impact and absenteeism only
> 16.3%** — a ratio of roughly **5:1**. Annualised, that is **₹1.13 crore** for a
> 120-person company.

That inversion is the kind of insight a percentage-based HR dashboard cannot
produce, and it is what this project is built to surface.

## Project Overview

Most mid-sized companies record attendance diligently and analyse it rarely. The
data drives payroll, then goes cold. This project treats attendance as a
management information asset instead, and answers four questions with evidence:

1. Does attendance genuinely differ across departments, or is that just noise?
2. Is attendance actually related to performance — and how strongly?
3. What does poor attendance and overtime *cost*, in rupees?
4. Which specific employees need intervention, and on what defensible basis?

**No machine learning is used.** That is a deliberate design decision, not a
limitation: in HR, decisions affect individual livelihoods and must be
explainable to the person affected. Every number this system produces traces to
an explicit, auditable calculation.

## Features

**Data pipeline**
- Simulated dataset generator — 120 employees × 6 months ≈ **15,480 records**,
  with absence modelled as multi-day *spells* and a latent engagement factor
  driving attendance, punctuality and performance
- Cleaning pipeline: deduplication, categorical validation, date handling, and
  per-column missing-value imputation using employee-specific medians
- Engineered KPIs: attendance %, monthly attendance, total leaves, average
  working hours, overtime totals, late-arrival counts

**Statistical analysis** *(the MBA layer)*
- **5 formal hypotheses** tested at α = 0.05 — chi-square tests of independence,
  one-way ANOVA with Levene's test and Tukey HSD post-hoc, Pearson correlation,
  and Welch's independent-samples t-test
- **Effect sizes reported alongside every p-value** (Cramér's V, η², Cohen's d) —
  because with 15,480 rows, significance testing alone manufactures findings that
  do not merit action
- Descriptive statistics with skewness/kurtosis, Shapiro–Wilk normality tests,
  and a full correlation matrix

**Business impact modelling**
- **Bradford Factor** (S² × D) — the industry-standard absenteeism index, which
  weights *disruptive scattered absence* far more heavily than planned blocks
- Cost of absenteeism and overtime, the latter at the statutory **2× rate**
  (Factories Act, 1948, Sec. 59)
- **Rule-based employee risk scoring** — five transparent, self-calibrating rules;
  every flag is explainable to the employee it concerns
- Costed intervention business case with ROI

**Delivery**
- Interactive **Streamlit dashboard**: 6 KPI cards, 8 charts, 4 cross-filtering
  slicers, a Business Impact section, and an exportable HR watchlist
- **6 formatted Excel reports** ready to circulate to management
- **14 analysis charts** (Matplotlib)
- Full **MBA capstone report** as a submission-ready Word document — 8 chapters,
  31 tables, literature review, bibliography and 4 annexures

## Tech Stack

| Layer | Tool |
|---|---|
| Language | Python 3.14 |
| Data manipulation | Pandas, NumPy |
| Statistical testing | SciPy, Statsmodels |
| Visualisation (static) | Matplotlib |
| Visualisation (interactive) | Streamlit + Plotly |
| Reporting | openpyxl |
| Notebook | Jupyter |
| Version control | Git / GitHub |

## Folder Structure

```
Employee_Attendance_Project/
│
├── Dataset/                        # Raw, cleaned, and summarised data (.xlsx)
├── Python/
│   ├── data_generation.py          # Simulated dataset generator
│   ├── data_cleaning.py            # Dedupe, validate, impute, engineer
│   ├── analysis.py                 # 11 exploratory charts
│   ├── statistical_analysis.py     # Hypothesis testing H1–H5 + effect sizes
│   ├── business_metrics.py         # Bradford Factor, costing, risk scoring
│   ├── report_generation.py        # 4 formatted Excel HR reports
│   └── EDA_Notebook.ipynb          # Interactive exploration
├── Dashboard/
│   └── dashboard.py                # Streamlit application
├── Reports/                        # 6 Excel reports
├── Images/                         # 14 charts
├── requirements.txt
└── README.md
```

## How to Run

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Run the pipeline (from the `Python/` folder)

```bash
cd Python
python data_generation.py
python data_cleaning.py
python analysis.py
python statistical_analysis.py
python business_metrics.py
python report_generation.py
```

### 3. Launch the dashboard

```bash
cd Dashboard
python -m streamlit run dashboard.py
```

Opens at `http://localhost:8501`.

*(Use `python -m streamlit` rather than a bare `streamlit` command — on many
Windows installs the `streamlit.exe` shim is not on PATH, but the module form
always works.)*

### In VS Code

Open the `Employee_Attendance_Project` folder, then use the integrated terminal
(``Ctrl+` ``) and run the commands above. Open `Python/EDA_Notebook.ipynb`
directly in VS Code to explore the analysis interactively (requires the Python
and Jupyter extensions).

## Screenshots

Charts generated by `Python/analysis.py` and `Python/business_metrics.py`:

| Department Attendance | Monthly Trend | Leave Distribution |
|---|---|---|
| ![Department Attendance](Images/01_department_wise_attendance.png) | ![Monthly Trend](Images/02_monthly_attendance_trend.png) | ![Leave Distribution](Images/04_leave_type_distribution.png) |

| Attendance vs Performance | Correlation Heatmap | Cost by Department |
|---|---|---|
| ![Correlation](Images/11_attendance_vs_performance_correlation.png) | ![Heatmap](Images/12_correlation_heatmap.png) | ![Cost](Images/14_cost_of_absenteeism_by_department.png) |

*(Dashboard screenshots: run the dashboard and capture the pages into `Images/`.)*

## Results Snapshot

| Metric | Result |
|---|---|
| Overall attendance | **93.84%** |
| Mean absenteeism rate | **2.04%** |
| Attendance ↔ Performance | r = **0.358** (p < 0.001) — explains only **12.8%** of variance |
| Lateness ↔ Performance | r = **−0.424** — a *stronger* signal than attendance |
| Six-month cost impact | **₹56.69 lakh** (overtime 83.7%, absence 16.3%) |
| Annualised impact | **₹1.13 crore** (~₹94,000 per employee) |
| Employees flagged high-risk | **14 of 120** (11.7%) |
| Above Bradford warning threshold | **9 of 120** (7.5%) |

**Hypothesis testing summary (α = 0.05)**

| Hypothesis | Test | p-value | Effect size | Decision |
|---|---|---|---|---|
| H1: Attendance ~ Department | Chi-square | 0.0001 | V = 0.035 *(negligible)* | Reject H₀ |
| H2: Performance ~ Department | One-way ANOVA | 0.2298 | η² = 0.068 | Fail to reject H₀ |
| H3: Attendance ~ Performance | Pearson | 0.0001 | r² = 0.128 | Reject H₀ |
| H4: Attendance ~ Punctuality | Welch t-test | 0.0418 | d = 0.385 | Reject H₀ |
| H5: Lateness ~ Seniority | Chi-square | 0.3303 | V = 0.012 *(negligible)* | Fail to reject H₀ |

Note H1: statistically significant, but with a **negligible effect size**. A
manager reading only the p-value would restructure departmental policy over a
3-point spread. This is exactly why effect sizes are reported throughout.

Full statistical output is written to `Reports/Statistical_Analysis_Report.xlsx`
and `Reports/Business_Impact_Analysis.xlsx`.

## ⚠️ Note on the Data

**The dataset is simulated**, generated by `Python/data_generation.py`. It does
not represent any real organisation or individual, and the statistical results
describe the simulated data — they are **not empirical findings about a real
workforce** and must not be cited as such.

The simulation is grounded in the literature (absence modelled as multi-day
spells; a latent engagement factor driving attendance, punctuality and
performance per Harter, Schmidt & Hayes, 2002), and the disclosure is made in
full in Section 3.2 of the capstone report.

**The pipeline runs on real data without any code changes** — drop a real export
into `Dataset/raw_attendance_data.xlsx` and run from `data_cleaning.py` onward.

## Future Improvements

- Validate the system against a real organisational dataset
- Extend to 24–36 months to enable seasonality and trend analysis
- Test whether the risk score predicts actual attrition — the highest-value
  extension, converting a descriptive instrument into a validated leading indicator
- Expand the cost model to include replacement, service-level and supervisory costs
- Connect to a live database with scheduled refresh instead of Excel exports

---

*MBA Capstone Project. No machine learning used — every metric is a direct,
explainable calculation, auditable by design.*
