"""
Employee Attendance Analysis and Performance Monitoring System
----------------------------------------------------------------
Package: app

The analytical core of the system. Every calculation lives here, and
nothing in this package reads or writes a hard-coded file path.

That separation is deliberate. The same functions are called by two
different front ends:

    Python/*.py        command-line pipeline (batch processing)
    Dashboard/         Streamlit web application (self-service upload)

Because both share this package, a change to the Bradford Factor formula
or the costing model takes effect everywhere at once. There is no second
copy of the business logic to drift out of sync.

Module map
----------
    config      Company-specific settings (working days, overtime rate, thresholds)
    schema      The expected column contract for an attendance file
    validation  Checks an uploaded file against that contract
    cleaning    Deduplication, validation, imputation, feature engineering
    metrics     Employee- and month-level aggregation
    statistics  Descriptive statistics and hypothesis testing
    business    Bradford Factor, cost modelling, risk scoring
    reporting   Formatted Excel workbook generation
    database    SQLite persistence and upload history
"""

__version__ = "2.0.0"
__all__ = [
    "config",
    "schema",
    "validation",
    "cleaning",
    "metrics",
    "statistics",
    "business",
    "reporting",
    "database",
]
