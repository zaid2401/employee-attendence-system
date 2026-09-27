# 📊 Employee Attendance Analysis and Performance Monitoring System

A **production-ready HR analytics application**. Upload your organisation's
attendance export and it validates the file, cleans it, tests five hypotheses,
costs the result in rupees, flags the employees who need intervention, and
generates the reports — through a web interface or the command line.

Built entirely in Python. Developed as an **MBA Capstone Project**.

---

## The Central Finding

> Most organisations are measuring the wrong thing.
>
> Absenteeism gets the managerial attention. But once both are costed,
> **overtime accounts for 83.7% of the financial impact and absenteeism only
> 16.3%** — a ratio of roughly **5:1**. Annualised, that is **₹1.13 crore** for a
> 120-person company.

Absence is rare (2% of days) and costs one times the daily wage. Overtime is
common and costs **twice** the hourly rate under the Factories Act. A percentage
based dashboard cannot surface that inversion; a costed one does immediately.

## What makes it production-ready

This is not a script that analyses one fixed file.

| Capability | What it does |
|---|---|
| **File upload** | Any `.xlsx`, `.xls`, `.csv` or `.tsv` attendance export |
| **Schema validation** | Rejects bad files with actionable errors, never a stack trace |
| **Fuzzy header matching** | `emp_id`, `Employee Code`, `EMPLOYEE ID` all understood |
| **Value normalisation** | `P`, `Present`, `1`, `WFH` all map to Present |
| **Graceful degradation** | Only 4 columns required; missing ones are synthesised, and analysis that genuinely needs them is disabled rather than faked |
| **SQLite persistence** | Upload history — compare this quarter with last |
| **Configuration UI** | Working days, overtime rate, risk weights, thresholds — per company |
| **Template download** | Users get a correctly shaped file instead of a spec to interpret |
| **Demonstration mode** | Generate simulated data on demand, segregated monthly, for demos without a real export |
| **107 automated tests** | The Bradford and costing maths is verified against hand-worked figures |
| **Shared core** | Web app and CLI call the *same* package — no duplicated logic |

## Architecture

The analytical core is a package. Two front ends call it, so there is exactly
one implementation of every calculation.

```
                        ┌───────────────────────┐
                        │      app/ package     │
                        │  ─────────────────    │
     ┌─────────────────▶│  validation           │◀─────────────────┐
     │                  │  cleaning             │                  │
     │                  │  metrics              │                  │
     │                  │  statistics           │                  │
     │                  │  business             │                  │
     │                  │  reporting            │                  │
     │                  │  database · config    │                  │
     │                  └───────────────────────┘                  │
     │                                                             │
┌────┴─────────┐                                        ┌──────────┴────────┐
│  Dashboard/  │                                        │     Python/       │
│  Streamlit   │                                        │  CLI pipeline     │
│  6 pages     │                                        │  batch processing │
└──────────────┘                                        └───────────────────┘
     │                                                             │
     └──────────────────▶  data/attendance.db  ◀──────────────────┘
                           (shared SQLite store)
```

A dataset processed by the CLI appears in the dashboard automatically, and
vice versa.

## Features

**Data pipeline**
- Upload validation with severity-ranked findings (error / warning / info)
- Deduplication on employee + date, categorical validation, range clipping
- Per-column imputation: employee median for recording gaps, structural zero
  for non-present days, and **null preserved** where a value is genuinely not
  applicable rather than missing

**Statistical analysis (report output, not a dashboard page)**
- The dashboard shows what happened and what it costs. Statistical analysis
  belongs in the written report, so it is produced there rather than on screen.
- **Key Findings** lead the workbook — each conclusion with the number, what it
  means in plain words, and the action it implies
- **5 hypotheses** at α = 0.05 — chi-square, one-way ANOVA (Levene's test and
  Tukey HSD post-hoc), Pearson correlation, Welch's t-test
- **Effect sizes beside every p-value** (Cramér's V, η², Cohen's d) — because on
  15,000 rows significance alone will flag associations too small to act on
- **Notable relationships** ranked by strength, with arithmetic artefacts
  excluded rather than shown and disclaimed
- Tests **refuse to run** on insufficient data rather than returning a
  meaningless number

**Business impact**
- **Bradford Factor** (S² × D) with configurable trigger bands
- Absence and overtime costing at the statutory **2× rate**
- **Rule-based risk scoring** — five transparent, self-calibrating rules
- Costed intervention business case with ROI

**Delivery**
- 5-page Streamlit application
- 6 formatted Excel reports, each with an Assumptions sheet
- 14 static charts for printed reports

## Tech Stack

| Layer | Tool |
|---|---|
| Language | Python 3.14 |
| Data | Pandas, NumPy |
| Statistics | SciPy, Statsmodels |
| Visualisation | Plotly (interactive), Matplotlib (static) |
| Web application | Streamlit |
| Persistence | SQLite |
| Reporting | openpyxl |
| Testing | pytest |

## Folder Structure

```
Employee_Attendance_Project/
│
├── app/                            # Analytical core — no file paths, no printing
│   ├── config.py                   # Company assumptions, persisted to config.json
│   ├── generator.py                # Simulated data + monthly segregation
│   ├── schema.py                   # Column contract + alias maps
│   ├── validation.py               # Upload checks → ValidationReport
│   ├── cleaning.py                 # Repair + feature engineering
│   ├── metrics.py                  # Employee / monthly / department aggregation
│   ├── statistics.py               # Hypothesis tests with effect sizes
│   ├── business.py                 # Bradford, costing, risk scoring
│   ├── reporting.py                # Excel workbook builders
│   └── database.py                 # SQLite persistence
│
├── Dashboard/
<<<<<<< HEAD
│   └── dashboard.py                # Streamlit application
├── Reports/                        # 6 Excel reports
=======
│   ├── dashboard.py                # Entry point, navigation
│   └── views/                      # One module per page
│       ├── upload.py  generate.py  overview.py
│       ├── business_view.py  reports_view.py  settings_view.py
│       ├── state.py                # Shared session state + caching
│       └── theme.py                # Chart palette and helpers
│
├── Python/                         # Command-line front end
│   ├── run_pipeline.py             # ⭐ Full pipeline in one command
│   ├── data_generation.py          # Sample data generator
│   ├── data_cleaning.py            # Thin wrappers over app/
│   ├── analysis.py  charts.py
│   ├── statistical_analysis.py
│   ├── business_metrics.py
│   ├── report_generation.py
│   └── EDA_Notebook.ipynb
│
├── tests/test_analysis.py          # 107 tests
├── Dataset/  (+ Dataset/monthly/)  Reports/  Images/  data/
>>>>>>> 1e4586c (Final project)
├── requirements.txt
└── README.md
```

## Quick Start

```bash
pip install -r requirements.txt
```

### Run the web application

```bash
cd Dashboard
python -m streamlit run dashboard.py
```

Opens at `http://localhost:8501`. Go to **Upload Data**, download the template
or upload your own export, and the analysis follows automatically.

No data to hand? Open **Generate Demo Data** — see below.

*(Use `python -m streamlit`, not a bare `streamlit` — on many Windows installs
the `streamlit.exe` shim is not on PATH, but the module form always works.)*

### Run the command-line pipeline

<<<<<<< HEAD
=======
```bash
cd Python
python run_pipeline.py --input "C:\path\to\your_export.xlsx" --save-db --name "Q1 FY26"
```

Validates, cleans, tests, costs, charts and reports in one command. `--save-db`
makes the result visible in the dashboard.

To process the bundled sample instead:

```bash
cd Python
python data_generation.py
python run_pipeline.py
```

### Run the tests

```bash
python -m pytest tests -v
```

## Demonstration Mode

The **Generate Demo Data** page creates simulated attendance records on demand,
so the system can be shown working end to end without a real HR export.

Choose headcount, date range, and random seed — the same seed reproduces the
dataset exactly, so a demonstration is repeatable. Two realism toggles matter:

- **Seasonal variation** raises absence during the monsoon and festival months
  and lowers it at financial year end, so the monthly trend chart shows a
  pattern worth discussing rather than flat noise (typically a 3–5 percentage
  point spread).
- **Data quality issues** injects missing values and duplicate rows, so the
  validation and cleaning stages visibly catch something during a demo.

### Monthly segregation

Generated data is **segregated by month by default** — one stored dataset per
calendar month rather than a single combined file.

This mirrors how HR data actually arrives: one export at the end of each payroll
cycle. It also makes the upload history meaningful, since you can switch between
months in the sidebar and compare them. Each month stands alone as a fully
analysable dataset.

```
[SIMULATED] Demo — January 2026    1,100 records   50 employees
[SIMULATED] Demo — February 2026   1,000 records   50 employees
[SIMULATED] Demo — March 2026      1,100 records   50 employees
[SIMULATED] Demo — April 2026      1,100 records   50 employees
```

Every generated dataset carries a **`[SIMULATED]`** prefix, so it can never be
confused with a genuine upload. Individual months can also be downloaded as
Excel files and re-uploaded through the Upload page to demonstrate the
validation flow.

The same thing from the command line:

```bash
cd Python
python data_generation.py --employees 120 --monthly --save-db
```

| Flag | Effect |
|---|---|
| `--employees N` | Headcount to simulate |
| `--start` / `--end` | Period, as `YYYY-MM-DD` |
| `--seed N` | Reproducibility |
| `--monthly` | Write one file per month into `Dataset/monthly/` |
| `--save-db` | Store for the dashboard (one dataset per month with `--monthly`) |
| `--no-seasonality` | Flat absence rates |
| `--clean` | Skip injecting missing values and duplicates |

## Using Your Own Data

**Only four columns are required:** `Employee ID`, `Department`, `Date`,
`Attendance Status`. Everything else is optional.

Headers are matched loosely and values normalised, so a real HRMS export
usually loads without editing:

| Your file says | Interpreted as |
|---|---|
| `emp_id`, `Employee Code`, `EMPLOYEE ID` | Employee ID |
| `DEPT`, `dept` | Department |
| `attendance date`, `work date` | Date |
| `P`, `present`, `1`, `WFH` | Present |
| `A`, `0`, `no show` | Absent |
| `Y`, `TRUE`, `late` | Late Arrival = Yes |

Missing optional columns are created with safe defaults. Analysis that
genuinely needs a column is **disabled rather than faked** — without `Salary`,
attendance and statistical analysis run in full while financial impact reports
as unavailable.

Download the blank template from the Upload page to see the exact format.

## Configuration

Every business assumption is editable on the **Settings** page and persists to
`config.json`:

| Setting | Default | Why it matters |
|---|---|---|
| Working days per month | 22 | Use 26 for six-day operations |
| Standard hours per day | 8 | Basis for the hourly wage |
| **Salary basis** | monthly | Getting this wrong scales every cost by 12 |
| Overtime multiplier | 2.0× | Factories Act, 1948, Sec. 59 (India) |
| Bradford thresholds | 51 / 125 / 450 | Trigger points for each action band |
| Risk weights | 30/25/20/15/10 | Must total 100 |
| Significance level | 0.05 | Convention in management research |

>>>>>>> 1e4586c (Final project)
## Results Snapshot

*(From the bundled sample dataset — 15,480 records, 120 employees, 6 months.)*

| Metric | Result |
|---|---|
| Overall attendance | **93.84%** |
| Absenteeism rate | **2.04%** |
| Attendance ↔ Performance | r = **0.358** — explains only **12.8%** of variance |
| Lateness ↔ Performance | r = **−0.424** — a *stronger* signal than attendance |
| Six-month cost | **₹56.69 lakh** (overtime 83.7%, absence 16.3%) |
| Annualised | **₹1.13 crore** (~₹94,000 per employee) |
| High-risk employees | **14 of 120** (11.7%) |
| Above Bradford threshold | **9 of 120** (7.5%) |

**Hypothesis testing (α = 0.05)**

| Hypothesis | Test | p | Effect size | Decision |
|---|---|---|---|---|
| H1: Attendance ~ Department | Chi-square | 0.0001 | V = 0.035 *(negligible)* | Reject H₀ |
| H2: Performance ~ Department | ANOVA | 0.2298 | η² = 0.068 | Fail to reject H₀ |
| H3: Attendance ~ Performance | Pearson | 0.0001 | r² = 0.128 | Reject H₀ |
| H4: Attendance ~ Punctuality | Welch t-test | 0.0418 | d = 0.385 | Reject H₀ |
| H5: Lateness ~ Seniority | Chi-square | 0.3303 | V = 0.012 *(negligible)* | Fail to reject H₀ |

**Note H1:** statistically significant with a **negligible effect size**. A
manager reading only the p-value would restructure departmental policy over a
3-point spread. This is precisely why effect sizes are reported throughout.

## Why No Machine Learning

A deliberate design decision, not a limitation.

This system flags individual employees for managerial intervention. If someone
is flagged, HR must be able to tell them **why**, and the employee must be able
to contest it. The risk model gives an exact answer: *"low attendance, high
Bradford Factor and frequent lateness — 65 points."*

A tree ensemble might rank marginally better. It cannot be explained in an
appraisal meeting. Where the output affects someone's livelihood and may be
challenged, **explainability outweighs marginal accuracy**.

Every figure the system produces traces to an explicit, auditable calculation.

## ⚠️ Note on the Bundled Sample

The dataset in `Dataset/` is **simulated**, generated by `data_generation.py`,
and is there so the application can be explored before you have data of your
own. It does not represent any real organisation, and its statistics are **not
empirical findings about a real workforce**.

The simulation is grounded in the literature — absence modelled as multi-day
spells, and a latent engagement factor driving attendance, punctuality and
performance together (Harter, Schmidt & Hayes, 2002).

**The system is built for real data.** Upload your own file and none of the
above applies.

## Future Improvements

- Role-based access control and an audit log (the watchlist holds sensitive
  personal assessments)
- Direct HRMS database connection with scheduled refresh, replacing file upload
- Test whether the risk score predicts actual attrition — the highest-value
  extension, turning a descriptive instrument into a validated leading indicator
- Expand the cost model to include replacement, service-level and supervisory costs
- Longitudinal comparison across stored datasets

---

*MBA Capstone Project. No machine learning — every metric is a direct,
explainable calculation, auditable by design.*
