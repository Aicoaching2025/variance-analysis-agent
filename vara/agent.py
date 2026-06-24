"""Orchestration -- the agent loop that ties detect -> diagnose -> route -> narrate.

`scan()` runs one full pass over a forecast-vs-actuals dataset and returns a
structured set of Findings plus a portfolio-level digest. This is the unit a
"runs 24/7" deployment would call on a schedule; the CLI wraps it once.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from .detect import Variance, detect_variances
from .diagnose import Diagnosis, diagnose
from .narrate import DEFAULT_MODEL, narrate_finding
from .route import Routing, route_finding


@dataclass
class Finding:
    variance: Variance
    diagnosis: Diagnosis
    routing: Routing
    narrative: str
    narrative_source: str        # 'claude' | 'template'

    def to_dict(self) -> dict:
        v = self.variance
        d = self.diagnosis
        return {
            "kpi": v.kpi,
            "period": v.period,
            "headline": v.headline(),
            "severity": v.severity,
            "favorable": v.favorable,
            "unit": v.unit,
            "forecast": round(v.forecast, 2),
            "actual": round(v.actual, 2),
            "abs_variance": round(v.abs_variance, 2),
            "pct_variance": round(v.pct_variance, 4),
            "dominant_driver": (
                {
                    "dimension": d.dominant.dimension,
                    "slice": d.dominant.slice,
                    "share": round(d.dominant.share, 3),
                }
                if d.dominant
                else None
            ),
            "correlated": [
                {"kpi": c.kpi, "pct_variance": round(c.pct_variance, 4), "favorable": c.favorable}
                for c in d.correlated[:3]
            ],
            "owner": self.routing.owner,
            "notify": self.routing.notify,
            "recommended_action": self.routing.recommended_action,
            "narrative": self.narrative,
            "narrative_source": self.narrative_source,
        }


@dataclass
class ScanResult:
    findings: list[Finding] = field(default_factory=list)
    periods: list[str] = field(default_factory=list)
    threshold: float = 0.05
    narrative_source: str = "template"  # 'claude' if any finding used the LLM

    def digest(self) -> dict:
        paging = [f for f in self.findings if f.routing.notify == "page"]
        by_owner: dict[str, int] = {}
        for f in self.findings:
            by_owner[f.routing.owner] = by_owner.get(f.routing.owner, 0) + 1
        unfavorable = sum(1 for f in self.findings if not f.variance.favorable)
        return {
            "total_findings": len(self.findings),
            "unfavorable": unfavorable,
            "favorable": len(self.findings) - unfavorable,
            "paging": len(paging),
            "by_owner": by_owner,
            "periods_scanned": self.periods,
            "threshold": self.threshold,
            "narrative_source": self.narrative_source,
        }


def scan(
    df: pd.DataFrame,
    dims: list[str],
    threshold: float = 0.05,
    periods: list[str] | None = None,
    mode: str = "auto",
    model: str = DEFAULT_MODEL,
    max_findings: int | None = None,
) -> ScanResult:
    variances = detect_variances(df, threshold=threshold, periods=periods)
    if max_findings is not None:
        variances = variances[:max_findings]

    findings: list[Finding] = []
    any_claude = False
    for v in variances:
        diag = diagnose(df, v, dims, correlate_threshold=threshold)
        routing = route_finding(diag)
        narrative, source = narrate_finding(diag, routing, mode=mode, model=model)
        any_claude = any_claude or source == "claude"
        findings.append(
            Finding(
                variance=v,
                diagnosis=diag,
                routing=routing,
                narrative=narrative,
                narrative_source=source,
            )
        )

    scanned_periods = sorted({v.period for v in variances}) or (periods or [])
    return ScanResult(
        findings=findings,
        periods=scanned_periods,
        threshold=threshold,
        narrative_source="claude" if any_claude else "template",
    )
