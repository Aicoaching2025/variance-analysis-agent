"""Tests for vara. Run: python -m pytest -q

These assert the agent RECOVERS the baked-in root causes in the synthetic data
(generate_finance_data.py), which is the credibility check for the whole tool.
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from examples.generate_finance_data import generate  # noqa: E402
from vara import agent, detect, diagnose, ingest, report, route  # noqa: E402


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    df = generate(seed=42)
    path = tmp_path_factory.mktemp("data") / "fin.csv"
    df.to_csv(path, index=False)
    loaded, dims = ingest.load(str(path))
    return loaded, dims


def _find(variances, kpi, period):
    return [v for v in variances if v.kpi == kpi and v.period == period]


def test_ingest_detects_dimensions(data):
    df, dims = data
    assert dims == ["segment", "region", "channel"]
    assert len(df) == 1215


def test_detect_flags_and_orders(data):
    df, _ = data
    variances = detect.detect_variances(df, threshold=0.05)
    assert variances, "expected some flagged variances"
    # Sorted worst-first by absolute pct.
    pcts = [abs(v.pct_variance) for v in variances]
    assert pcts == sorted(pcts, reverse=True)


def test_detect_direction_and_favorability(data):
    df, _ = data
    variances = detect.detect_variances(df, threshold=0.05)
    # Churn is lower-is-better: an above-forecast churn must be UNFAVORABLE.
    churn = [v for v in variances if v.kpi == "churn_rate"]
    assert churn, "expected churn variances in Q2"
    for v in churn:
        if v.abs_variance > 0:
            assert not v.favorable


def test_story1_enterprise_churn_recovered(data):
    df, dims = data
    # Churn ran hot for Enterprise in Q2; diagnosis should point at Enterprise.
    variances = detect.detect_variances(df, threshold=0.05, periods=["2025-05"])
    churn = _find(variances, "churn_rate", "2025-05")
    assert churn, "expected a 2025-05 churn variance"
    diag = diagnose.diagnose(df, churn[0], dims)
    assert diag.dominant is not None
    assert diag.dominant.dimension == "segment"
    assert diag.dominant.slice == "Enterprise"
    # Churn is a driver KPI -> Customer Success owns it (never re-pointed away).
    assert route.route_finding(diag).owner == "Customer Success"


def test_story2_selfserve_cac_recovered(data):
    df, dims = data
    # The May campaign inflated CAC in Self-Serve.
    variances = detect.detect_variances(df, threshold=0.05, periods=["2025-05"])
    cac = _find(variances, "cac", "2025-05")
    assert cac, "expected a 2025-05 CAC variance"
    v = cac[0]
    assert not v.favorable  # CAC up is bad
    diag = diagnose.diagnose(df, v, dims)
    assert diag.dominant is not None
    assert diag.dominant.dimension == "channel"
    assert diag.dominant.slice == "Self-Serve"
    routing = route.route_finding(diag)
    assert routing.owner == "Marketing"


def test_routing_notify_tiers(data):
    df, dims = data
    variances = detect.detect_variances(df, threshold=0.05)
    for v in variances:
        diag = diagnose.diagnose(df, v, dims)
        r = route.route_finding(diag)
        assert r.notify in ("page", "digest", "log")
        # Favorable findings never page.
        if v.favorable:
            assert r.notify != "page"


def test_scan_template_mode_is_offline(data):
    df, dims = data
    result = agent.scan(df, dims, threshold=0.05, mode="template")
    assert result.findings
    assert result.narrative_source == "template"
    for f in result.findings:
        assert f.narrative_source == "template"
        assert f.narrative  # non-empty


def test_report_outputs(data, tmp_path):
    df, dims = data
    result = agent.scan(df, dims, threshold=0.05, mode="template")

    payload = report.to_json(result)
    assert "digest" in payload and "findings" in payload
    assert payload["digest"]["total_findings"] == len(result.findings)

    html = report.build_html(result, title="Test Brief")
    assert "<html" in html and "Variance" in html
    assert "#003366" in html  # design-system navy present

    jpath = tmp_path / "v.json"
    hpath = tmp_path / "v.html"
    report.write_json(result, str(jpath))
    report.write_html(result, str(hpath))
    assert jpath.exists() and hpath.exists()


def test_digest_counts_consistent(data):
    df, dims = data
    result = agent.scan(df, dims, threshold=0.05, mode="template")
    d = result.digest()
    assert d["favorable"] + d["unfavorable"] == d["total_findings"]
    assert sum(d["by_owner"].values()) == d["total_findings"]
