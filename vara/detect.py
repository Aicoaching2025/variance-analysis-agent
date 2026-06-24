"""Variance detection -- the deterministic stats core.

Aggregates the long-format data to a headline (period, kpi) grain, compares
actual vs forecast, classifies direction (favorable / unfavorable) using each
KPI's higher_is_better flag, and flags variances whose magnitude clears a
threshold. No LLM here -- this is pure arithmetic the agent can be trusted on.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

# Additive units roll up by summing; ratio units roll up by (unweighted) mean.
_ADDITIVE_UNITS = ("usd", "count")

# Severity bands on absolute percentage variance.
_SEVERITY_BANDS = [
    (0.30, "critical"),
    (0.15, "high"),
    (0.08, "medium"),
    (0.0, "low"),
]


@dataclass
class Variance:
    """A flagged headline divergence of one KPI in one period."""

    period: str
    kpi: str
    unit: str
    higher_is_better: bool
    forecast: float
    actual: float
    abs_variance: float          # actual - forecast
    pct_variance: float          # (actual - forecast) / forecast
    favorable: bool              # True if the move is good for the business
    severity: str                # low | medium | high | critical
    extra: dict = field(default_factory=dict)

    @property
    def direction(self) -> str:
        return "above" if self.abs_variance >= 0 else "below"

    def headline(self) -> str:
        sign = "+" if self.pct_variance >= 0 else ""
        return "{} {} forecast by {}{:.1%} in {}".format(
            self.kpi, self.direction, sign, self.pct_variance, self.period
        )


def _severity(pct: float) -> str:
    a = abs(pct)
    for cutoff, label in _SEVERITY_BANDS:
        if a >= cutoff:
            return label
    return "low"


def _aggregate(group: pd.DataFrame, unit: str) -> tuple[float, float]:
    if unit in _ADDITIVE_UNITS:
        return float(group["forecast"].sum()), float(group["actual"].sum())
    # Ratio: average across cells.
    return float(group["forecast"].mean()), float(group["actual"].mean())


def detect_variances(
    df: pd.DataFrame,
    threshold: float = 0.05,
    periods: list[str] | None = None,
) -> list[Variance]:
    """Return flagged variances, worst (by absolute pct) first.

    threshold: minimum |pct variance| to flag (default 5%).
    periods: restrict to these periods (default: all).
    """
    work = df.copy()
    work["period"] = work["period"].astype(str)
    if periods:
        work = work[work["period"].isin(set(periods))]

    out: list[Variance] = []
    for (period, kpi), group in work.groupby(["period", "kpi"], sort=False):
        unit = str(group["unit"].iloc[0])
        higher_is_better = bool(group["higher_is_better"].iloc[0])
        forecast, actual = _aggregate(group, unit)
        if forecast == 0:
            continue
        abs_var = actual - forecast
        pct_var = abs_var / forecast
        if abs(pct_var) < threshold:
            continue
        # Favorable if the actual moved in the "good" direction for this KPI.
        favorable = (abs_var > 0) == higher_is_better
        out.append(
            Variance(
                period=str(period),
                kpi=str(kpi),
                unit=unit,
                higher_is_better=higher_is_better,
                forecast=forecast,
                actual=actual,
                abs_variance=abs_var,
                pct_variance=pct_var,
                favorable=favorable,
                severity=_severity(pct_var),
            )
        )

    out.sort(key=lambda v: abs(v.pct_variance), reverse=True)
    return out
