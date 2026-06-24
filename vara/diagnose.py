"""Root-cause diagnosis -- the "runs diagnostic queries" step.

Given a flagged headline Variance, drill across each available dimension
(segment / region / channel) to localize where the divergence concentrated,
then check OTHER KPIs within that dominant slice for co-movement (e.g. a
revenue miss in Enterprise co-occurring with a churn spike in Enterprise).

Still deterministic: this is decomposition arithmetic, not model output.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .detect import Variance

_ADDITIVE_UNITS = ("usd", "count")


@dataclass
class SliceContribution:
    dimension: str
    slice: str
    forecast: float
    actual: float
    variance: float       # actual - forecast (additive) or mean deviation (ratio)
    share: float          # fraction of the headline variance this slice explains


@dataclass
class CorrelatedKpi:
    kpi: str
    pct_variance: float
    favorable: bool


@dataclass
class Diagnosis:
    variance: Variance
    contributors: dict[str, list[SliceContribution]] = field(default_factory=dict)
    dominant: SliceContribution | None = None
    correlated: list[CorrelatedKpi] = field(default_factory=list)

    def summary(self) -> str:
        if not self.dominant:
            return "No single dimension dominates; variance is broadly distributed."
        d = self.dominant
        return "Concentrated in {}={} ({:.0%} of the variance)".format(
            d.dimension, d.slice, d.share
        )


def _drill_dimension(
    cells: pd.DataFrame, dim: str, total_variance: float, additive: bool
) -> list[SliceContribution]:
    raw: list[SliceContribution] = []
    for slice_val, g in cells.groupby(dim, sort=False):
        if additive:
            f = float(g["forecast"].sum())
            a = float(g["actual"].sum())
        else:
            # Rate / ratio KPIs don't sum -- compare slice means.
            f = float(g["forecast"].mean())
            a = float(g["actual"].mean())
        raw.append(
            SliceContribution(
                dimension=dim, slice=str(slice_val), forecast=f, actual=a,
                variance=a - f, share=0.0,
            )
        )

    if additive:
        # Share = fraction of the headline variance this slice explains.
        for c in raw:
            c.share = c.variance / total_variance if total_variance != 0 else 0.0
        # Most-explaining slice (same direction as headline) first.
        raw.sort(key=lambda c: c.share, reverse=True)
    else:
        # Non-additive: "share" is a magnitude-concentration measure (0..1) --
        # how much of the total deviation across slices sits in this one.
        denom = sum(abs(c.variance) for c in raw) or 1.0
        for c in raw:
            c.share = abs(c.variance) / denom
        raw.sort(key=lambda c: c.share, reverse=True)
    return raw


def diagnose(
    df: pd.DataFrame,
    variance: Variance,
    dims: list[str],
    correlate_threshold: float = 0.05,
) -> Diagnosis:
    work = df.copy()
    work["period"] = work["period"].astype(str)
    cells = work[(work["period"] == variance.period) & (work["kpi"] == variance.kpi)]

    additive = variance.unit in _ADDITIVE_UNITS
    total_var = variance.abs_variance

    contributors: dict[str, list[SliceContribution]] = {}
    best: SliceContribution | None = None
    for dim in dims:
        if dim not in cells.columns:
            continue
        ranked = _drill_dimension(cells, dim, total_var, additive)
        contributors[dim] = ranked
        if ranked:
            top = ranked[0]
            # Best driver = highest share of the headline variance.
            if best is None or top.share > best.share:
                best = top

    correlated: list[CorrelatedKpi] = []
    if best is not None:
        # Look at other KPIs within the dominant slice, same period.
        slice_rows = work[
            (work["period"] == variance.period)
            & (work[best.dimension] == best.slice)
            & (work["kpi"] != variance.kpi)
        ]
        for kpi, g in slice_rows.groupby("kpi", sort=False):
            unit = str(g["unit"].iloc[0])
            higher_is_better = bool(g["higher_is_better"].iloc[0])
            if unit in _ADDITIVE_UNITS:
                f, a = float(g["forecast"].sum()), float(g["actual"].sum())
            else:
                f, a = float(g["forecast"].mean()), float(g["actual"].mean())
            if f == 0:
                continue
            pct = (a - f) / f
            if abs(pct) >= correlate_threshold:
                favorable = ((a - f) > 0) == higher_is_better
                correlated.append(
                    CorrelatedKpi(kpi=str(kpi), pct_variance=pct, favorable=favorable)
                )
        correlated.sort(key=lambda c: abs(c.pct_variance), reverse=True)

    return Diagnosis(
        variance=variance,
        contributors=contributors,
        dominant=best,
        correlated=correlated,
    )
