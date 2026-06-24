"""Narrative layer -- turns structured findings into exec-ready prose.

This is the only place an LLM is used. The deterministic stats already decided
WHAT happened and WHO owns it; Claude only phrases it for an executive reader.

Design goals:
  * Runs WITHOUT an API key -- falls back to a deterministic template so the
    agent and its HTML brief work anywhere (demos, CI, offline).
  * Upgrades to Anthropic Claude when ANTHROPIC_API_KEY is present and the
    `anthropic` SDK is installed.
  * The numbers in the output come from the structured facts, never invented by
    the model -- the prompt hands Claude the figures and asks only for phrasing.
"""
from __future__ import annotations

import json
import os

from .diagnose import Diagnosis
from .route import Routing

DEFAULT_MODEL = "claude-opus-4-8"


def _facts(diag: Diagnosis, routing: Routing) -> dict:
    v = diag.variance
    facts = {
        "kpi": v.kpi,
        "period": v.period,
        "headline": v.headline(),
        "favorable": v.favorable,
        "severity": v.severity,
        "forecast": round(v.forecast, 2),
        "actual": round(v.actual, 2),
        "pct_variance": round(v.pct_variance, 4),
        "unit": v.unit,
        "owner": routing.owner,
        "recommended_action": routing.recommended_action,
        "dominant_driver": None,
        "correlated_signals": [],
    }
    if diag.dominant:
        facts["dominant_driver"] = {
            "dimension": diag.dominant.dimension,
            "slice": diag.dominant.slice,
            "share_of_variance": round(diag.dominant.share, 3),
        }
    for c in diag.correlated[:3]:
        facts["correlated_signals"].append(
            {
                "kpi": c.kpi,
                "pct_variance": round(c.pct_variance, 4),
                "favorable": c.favorable,
            }
        )
    return facts


def _template_narrative(diag: Diagnosis, routing: Routing) -> str:
    v = diag.variance
    parts = [v.headline().capitalize() + "."]
    if diag.dominant and abs(diag.dominant.share) >= 0.25:
        parts.append(
            "The divergence is concentrated in {}={}, which accounts for about {:.0%} of the gap.".format(
                diag.dominant.dimension, diag.dominant.slice, abs(diag.dominant.share)
            )
        )
    if diag.correlated:
        c = diag.correlated[0]
        sign = "+" if c.pct_variance >= 0 else ""
        parts.append(
            "A probable driver: {} ran {}{:.0%} vs plan in the same slice.".format(
                c.kpi, sign, c.pct_variance
            )
        )
    parts.append("Owner: {}. {}".format(routing.owner, routing.recommended_action))
    return " ".join(parts)


def _client():
    """Return an Anthropic client if usable, else None (triggers template)."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    try:
        import anthropic  # noqa: WPS433 (lazy import is intentional)
    except ImportError:
        return None
    try:
        return anthropic.Anthropic()
    except Exception:
        return None


_SYSTEM = (
    "You are a financial analyst writing variance commentary for executives. "
    "Write 2-3 sentences. Lead with the outcome. Use ONLY the numbers provided "
    "in the facts -- never invent figures. Name the probable root cause when a "
    "correlated signal is given, and end with the owner and recommended action. "
    "Plain text, no markdown, no preamble."
)


def narrate_finding(
    diag: Diagnosis,
    routing: Routing,
    mode: str = "auto",
    model: str = DEFAULT_MODEL,
) -> tuple[str, str]:
    """Return (narrative, source) where source is 'claude' or 'template'."""
    facts = _facts(diag, routing)

    if mode == "template":
        return _template_narrative(diag, routing), "template"

    client = _client() if mode in ("auto", "claude") else None
    if client is None:
        return _template_narrative(diag, routing), "template"

    try:
        resp = client.messages.create(
            model=model,
            max_tokens=400,
            system=_SYSTEM,
            messages=[
                {
                    "role": "user",
                    "content": "Write the variance commentary for these facts:\n"
                    + json.dumps(facts, indent=2),
                }
            ],
        )
        text = "".join(b.text for b in resp.content if b.type == "text").strip()
        if not text:
            return _template_narrative(diag, routing), "template"
        return text, "claude"
    except Exception:
        # Any API failure degrades gracefully to the deterministic narrative.
        return _template_narrative(diag, routing), "template"
