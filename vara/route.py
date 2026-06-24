"""Stakeholder routing -- who owns this finding, and how loudly to page them.

Maps a diagnosed variance to an owning function and a notification tier based
on severity. Deterministic rules; the narrative layer phrases the ask, this
layer decides the recipient. Designed so a "runs 24/7" agent routes findings to
Finance / Ops / Marketing / Customer Success without a human triaging first.
"""
from __future__ import annotations

from dataclasses import dataclass

from .detect import Variance
from .diagnose import Diagnosis

# Primary owner by KPI. The diagnosis can re-point ownership when the root
# cause lives in another KPI (e.g. a revenue miss caused by churn -> CS).
_KPI_OWNER = {
    "revenue": "Finance",
    "gross_margin": "Finance",
    "cac": "Marketing",
    "new_customers": "Marketing",
    "churn_rate": "Customer Success",
}

# When a finding's dominant dimension is a channel, marketing-owned channels
# pull ownership toward Marketing regardless of the headline KPI.
_MARKETING_CHANNELS = {"Self-Serve", "Partner"}

# "Driver" KPIs are root-cause levers; "symptom" KPIs (revenue, margin) are
# downstream effects. We only re-point a symptom toward a correlated driver --
# never a driver toward its own downstream symptom.
_DRIVER_KPIS = {"churn_rate", "cac", "new_customers"}

# Severity -> notification tier. "watch" logs only; higher tiers page.
_NOTIFY = {
    "critical": "page",
    "high": "page",
    "medium": "digest",
    "low": "log",
}


@dataclass
class Routing:
    owner: str
    notify: str           # page | digest | log
    severity: str
    recommended_action: str
    rationale: str


def _recommended_action(diag: Diagnosis) -> str:
    v = diag.variance
    kpi = v.kpi.lower()
    where = ""
    if diag.dominant:
        where = " in {}={}".format(diag.dominant.dimension, diag.dominant.slice)

    if not v.favorable:
        if "churn" in kpi:
            return "Launch retention review for at-risk accounts{}.".format(where)
        if "cac" in kpi:
            return "Audit acquisition spend efficiency{}; pause underperforming campaigns.".format(where)
        if "revenue" in kpi:
            return "Re-forecast pipeline{} and confirm whether the gap is timing or demand.".format(where)
        if "margin" in kpi:
            return "Review cost-of-delivery drivers{}.".format(where)
        return "Investigate the unfavorable {} variance{}.".format(v.kpi, where)
    # Favorable variance -- still worth a note: capture or bank the upside.
    return "Validate the favorable {} beat{} and decide whether to raise the forecast.".format(
        v.kpi, where
    )


def route_finding(diag: Diagnosis) -> Routing:
    v = diag.variance
    owner = _KPI_OWNER.get(v.kpi.lower(), "Finance")

    # Re-point a SYMPTOM KPI (e.g. revenue) toward a correlated DRIVER KPI
    # (e.g. churn) when the driver moved at least comparably. Never re-point a
    # driver toward its own downstream symptom.
    if diag.correlated and v.kpi.lower() not in _DRIVER_KPIS:
        for c in diag.correlated:
            if c.kpi.lower() in _DRIVER_KPIS and abs(c.pct_variance) > abs(v.pct_variance) * 0.6:
                owner = _KPI_OWNER.get(c.kpi.lower(), owner)
                break

    # Channel-driven findings in marketing channels route to Marketing.
    if diag.dominant and diag.dominant.dimension == "channel":
        if diag.dominant.slice in _MARKETING_CHANNELS and v.kpi.lower() in ("cac", "new_customers", "revenue"):
            owner = "Marketing"

    notify = _NOTIFY.get(v.severity, "log")
    # Favorable findings never page -- they inform, not alarm.
    if v.favorable and notify == "page":
        notify = "digest"

    rationale = "{} severity, {}.".format(v.severity, diag.summary().rstrip("."))

    return Routing(
        owner=owner,
        notify=notify,
        severity=v.severity,
        recommended_action=_recommended_action(diag),
        rationale=rationale,
    )
