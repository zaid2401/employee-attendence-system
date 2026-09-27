"""
Company-specific configuration.

Every business assumption in the system lives here rather than being
scattered through the analysis code. This matters for credibility: the
cost model's output is only defensible if the assumptions behind it are
visible and can be challenged.

A company with a six-day week, annual salary figures, or a different
overtime agreement changes these values and the entire analysis re-costs
itself. Nothing else needs editing.

Settings persist to config.json in the project root, so changes made in
the dashboard's Settings page survive a restart.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config.json"
DATA_DIR = PROJECT_ROOT / "data"
DATASET_DIR = PROJECT_ROOT / "Dataset"
REPORTS_DIR = PROJECT_ROOT / "Reports"
IMAGES_DIR = PROJECT_ROOT / "Images"


@dataclass
class AppConfig:
    """All company-specific assumptions, in one auditable place."""

    # --- Organisation ---
    company_name: str = "Your Organisation"
    currency_symbol: str = "₹"          # Indian Rupee

    # --- Working pattern ---
    working_days_per_month: int = 22
    standard_hours_per_day: float = 8.0

    # --- Pay ---
    # "monthly" or "annual" -- how the Salary column should be interpreted.
    # Getting this wrong silently scales every cost figure by 12, so it is
    # surfaced prominently in the Settings page rather than buried.
    salary_basis: str = "monthly"
    # Statutory rate under the Factories Act, 1948, Section 59 (India).
    overtime_multiplier: float = 2.0

    # --- Bradford Factor trigger bands ---
    bradford_concern: int = 51
    bradford_serious: int = 125
    bradford_critical: int = 450

    # --- Performance scale ---
    performance_scale_max: float = 5.0
    performance_concern_threshold: float = 3.0

    # --- Risk model weights (must total 100 for scores to read as percentages) ---
    risk_weight_low_attendance: int = 30
    risk_weight_bradford: int = 25
    risk_weight_performance: int = 20
    risk_weight_overtime: int = 15
    risk_weight_lateness: int = 10

    # --- Risk banding ---
    risk_medium_threshold: int = 21
    risk_high_threshold: int = 46

    # --- Statistics ---
    alpha: float = 0.05

    # --- Intervention business case ---
    target_improvement_pp: float = 2.0
    programme_cost_per_employee: float = 1500.0

    # --- Derived / bookkeeping ---
    notes: str = field(default="")

    # ------------------------------------------------------------------
    # Derived values
    # ------------------------------------------------------------------

    @property
    def monthly_salary_divisor(self) -> float:
        """Converts a Salary value into a monthly figure.

        Returns 12 when salaries are stored annually, 1 when monthly.
        """
        return 12.0 if self.salary_basis == "annual" else 1.0

    def daily_wage(self, salary):
        """Daily wage from a Salary value, honouring the configured basis.

        Accepts a scalar or a pandas Series.
        """
        monthly = salary / self.monthly_salary_divisor
        return monthly / self.working_days_per_month

    def hourly_wage(self, salary):
        return self.daily_wage(salary) / self.standard_hours_per_day

    @property
    def risk_weight_total(self) -> int:
        return (
            self.risk_weight_low_attendance
            + self.risk_weight_bradford
            + self.risk_weight_performance
            + self.risk_weight_overtime
            + self.risk_weight_lateness
        )

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def validate(self) -> list[str]:
        """Returns a list of human-readable problems, empty if the config is sound."""
        problems = []

        if not 1 <= self.working_days_per_month <= 31:
            problems.append("Working days per month must be between 1 and 31.")
        if not 1 <= self.standard_hours_per_day <= 24:
            problems.append("Standard hours per day must be between 1 and 24.")
        if self.overtime_multiplier < 1:
            problems.append("Overtime multiplier cannot be below 1.0 (that would pay less than the ordinary rate).")
        if self.salary_basis not in {"monthly", "annual"}:
            problems.append("Salary basis must be either 'monthly' or 'annual'.")
        if not self.bradford_concern < self.bradford_serious < self.bradford_critical:
            problems.append("Bradford bands must increase: concern < serious < critical.")
        if not 0 < self.alpha < 1:
            problems.append("Significance level (alpha) must be between 0 and 1.")
        if self.risk_weight_total != 100:
            problems.append(
                f"Risk weights total {self.risk_weight_total}, not 100. "
                "Scores will not read as an out-of-100 figure."
            )
        if not self.risk_medium_threshold < self.risk_high_threshold:
            problems.append("Risk medium threshold must be below the high threshold.")
        if self.performance_concern_threshold >= self.performance_scale_max:
            problems.append("Performance concern threshold must be below the scale maximum.")

        return problems

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def save(self, path: Path | None = None) -> Path:
        path = Path(path) if path else CONFIG_PATH
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        return path

    @classmethod
    def load(cls, path: Path | None = None) -> "AppConfig":
        """Loads saved settings, falling back to defaults.

        Unknown keys in the file are ignored rather than raising, so a
        config written by an older version still loads after new settings
        are added.
        """
        path = Path(path) if path else CONFIG_PATH
        if not path.exists():
            return cls()

        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return cls()

        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in raw.items() if k in known})

    def to_dict(self) -> dict:
        return asdict(self)

    def assumptions_table(self) -> list[tuple[str, str]]:
        """Human-readable assumption list, for display in reports and the UI."""
        sym = self.currency_symbol
        return [
            ("Organisation", self.company_name),
            ("Working days per month", str(self.working_days_per_month)),
            ("Standard hours per day", f"{self.standard_hours_per_day:g}"),
            ("Salary basis", self.salary_basis.capitalize()),
            ("Overtime multiplier", f"{self.overtime_multiplier:g}x ordinary wage"),
            ("Currency", sym),
            ("Bradford warning threshold", str(self.bradford_serious)),
            ("Performance concern below", f"{self.performance_concern_threshold:g} / {self.performance_scale_max:g}"),
            ("Significance level", f"{self.alpha}"),
        ]


def load_config() -> AppConfig:
    """Convenience loader used throughout the application."""
    return AppConfig.load()


def configure_console() -> None:
    """Switches stdout/stderr to UTF-8 so currency symbols print safely.

    Windows terminals default to the cp1252 code page, which cannot encode
    the rupee sign and raises UnicodeEncodeError mid-report. Any command
    line script that prints a currency figure should call this first.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            # Not a reconfigurable stream (redirected to a pipe, for example).
            pass


def ensure_directories() -> None:
    """Creates the output folders if they are absent.

    These hold generated artefacts only and are excluded from version
    control, so they will not exist on a fresh clone.
    """
    for directory in (DATA_DIR, DATASET_DIR, REPORTS_DIR, IMAGES_DIR):
        directory.mkdir(parents=True, exist_ok=True)
