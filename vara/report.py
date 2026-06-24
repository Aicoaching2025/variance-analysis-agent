"""Reporting -- JSON + a self-contained HTML variance brief.

The HTML reuses the portfolio's stakeholder design system (navy #003366 /
cyan #0099CC), so this brief sits visually alongside Apps 3 and 4. No external
assets: a single file you can email, commit, or open offline.
"""
from __future__ import annotations

import html
import json

from .agent import Finding, ScanResult

# Design-system tokens (shared with the stakeholder dashboard / monitoring app).
NAVY = "#003366"
MID = "#006699"
CYAN = "#0099CC"
PALE = "#B3C7E6"

_SEVERITY_COLOR = {
    "critical": "#B00020",
    "high": "#D9663B",
    "medium": "#C8961E",
    "low": "#5A6B7B",
}
_NOTIFY_LABEL = {"page": "PAGE", "digest": "DIGEST", "log": "LOG"}


def to_json(result: ScanResult) -> dict:
    return {
        "digest": result.digest(),
        "findings": [f.to_dict() for f in result.findings],
    }


def write_json(result: ScanResult, path: str) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(to_json(result), fh, indent=2)


def _fmt_value(value: float, unit: str) -> str:
    if unit == "usd":
        return "${:,.0f}".format(value)
    if unit == "rate":
        return "${:,.0f}".format(value)  # per-unit dollar rate, e.g. CAC
    if unit == "count":
        return "{:,.0f}".format(value)
    if unit == "ratio":
        return "{:.1%}".format(value)
    return "{:,.2f}".format(value)


def _finding_card(f: Finding) -> str:
    v = f.variance
    sev_color = _SEVERITY_COLOR.get(v.severity, "#5A6B7B")
    fav = "FAVORABLE" if v.favorable else "UNFAVORABLE"
    fav_color = "#1E7A46" if v.favorable else "#B00020"
    sign = "+" if v.pct_variance >= 0 else ""

    corr = ""
    if f.diagnosis.correlated:
        items = "".join(
            "<li>{} <strong>{}{:.1%}</strong> vs plan</li>".format(
                html.escape(c.kpi), "+" if c.pct_variance >= 0 else "", c.pct_variance
            )
            for c in f.diagnosis.correlated[:3]
        )
        corr = '<div class="corr"><span class="lbl">Correlated signals</span><ul>{}</ul></div>'.format(items)

    driver = "Broadly distributed"
    if f.diagnosis.dominant:
        d = f.diagnosis.dominant
        driver = "{} = {} ({:.0%} of variance)".format(
            html.escape(d.dimension), html.escape(d.slice), abs(d.share)
        )

    return """
    <article class="card">
      <div class="card-head">
        <span class="sev" style="background:{sev_color}">{sev}</span>
        <span class="fav" style="color:{fav_color}">{fav}</span>
        <span class="notify">{notify}</span>
        <span class="owner">{owner}</span>
      </div>
      <h3>{headline}</h3>
      <div class="metrics">
        <div><span class="lbl">Forecast</span><span class="val">{forecast}</span></div>
        <div><span class="lbl">Actual</span><span class="val">{actual}</span></div>
        <div><span class="lbl">Variance</span><span class="val" style="color:{fav_color}">{sign}{pct:.1%}</span></div>
      </div>
      <div class="driver"><span class="lbl">Root-cause drill</span> {driver}</div>
      {corr}
      <p class="narrative">{narrative}</p>
      <div class="action"><span class="lbl">Recommended action</span> {action}</div>
    </article>
    """.format(
        sev_color=sev_color,
        sev=v.severity.upper(),
        fav=fav,
        fav_color=fav_color,
        notify=_NOTIFY_LABEL.get(f.routing.notify, f.routing.notify.upper()),
        owner=html.escape(f.routing.owner),
        headline=html.escape(v.headline()),
        forecast=_fmt_value(v.forecast, v.unit),
        actual=_fmt_value(v.actual, v.unit),
        sign=sign,
        pct=v.pct_variance,
        driver=driver,
        corr=corr,
        narrative=html.escape(f.narrative),
        action=html.escape(f.routing.recommended_action),
    )


def build_html(result: ScanResult, title: str = "Variance Brief") -> str:
    digest = result.digest()
    by_owner = " | ".join(
        "{}: {}".format(html.escape(k), n) for k, n in sorted(digest["by_owner"].items())
    ) or "none"
    src = digest["narrative_source"]
    src_label = "Claude-generated commentary" if src == "claude" else "Template commentary (set ANTHROPIC_API_KEY for Claude)"

    cards = "".join(_finding_card(f) for f in result.findings) or (
        '<p class="empty">No variances cleared the threshold. All KPIs on plan.</p>'
    )

    periods = ", ".join(result.periods) if result.periods else "all"

    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{
    --navy: {navy}; --mid: {mid}; --cyan: {cyan}; --pale: {pale};
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif;
         color: #1c2430; background: #f4f7fb; }}
  header {{ background: linear-gradient(135deg, var(--navy), var(--mid)); color: #fff;
           padding: 28px 32px; }}
  header h1 {{ margin: 0 0 6px; font-size: 24px; }}
  header .sub {{ color: var(--pale); font-size: 13px; }}
  .kpis {{ display: flex; flex-wrap: wrap; gap: 16px; padding: 20px 32px; }}
  .kpi {{ background: #fff; border-radius: 10px; padding: 14px 18px; min-width: 130px;
         box-shadow: 0 1px 3px rgba(0,0,0,.08); border-left: 4px solid var(--cyan); }}
  .kpi .n {{ font-size: 26px; font-weight: 700; color: var(--navy); }}
  .kpi .l {{ font-size: 12px; color: #5a6b7b; text-transform: uppercase; letter-spacing: .04em; }}
  main {{ padding: 8px 32px 40px; }}
  .card {{ background: #fff; border-radius: 12px; padding: 18px 20px; margin-bottom: 16px;
          box-shadow: 0 1px 4px rgba(0,0,0,.08); }}
  .card-head {{ display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }}
  .card h3 {{ margin: 10px 0 12px; color: var(--navy); font-size: 17px; }}
  .sev {{ color: #fff; font-size: 11px; font-weight: 700; padding: 3px 9px; border-radius: 20px;
         letter-spacing: .05em; }}
  .fav {{ font-size: 11px; font-weight: 700; letter-spacing: .05em; }}
  .notify {{ font-size: 11px; color: #fff; background: var(--navy); padding: 3px 9px;
            border-radius: 20px; }}
  .owner {{ margin-left: auto; font-size: 12px; font-weight: 600; color: var(--mid);
           background: #eaf2fa; padding: 4px 12px; border-radius: 20px; }}
  .metrics {{ display: flex; gap: 26px; margin-bottom: 12px; }}
  .metrics .val {{ display: block; font-size: 20px; font-weight: 700; color: var(--navy); }}
  .lbl {{ font-size: 11px; color: #5a6b7b; text-transform: uppercase; letter-spacing: .04em; }}
  .driver {{ font-size: 14px; margin-bottom: 8px; }}
  .corr {{ background: #f7fafd; border-radius: 8px; padding: 8px 12px; margin-bottom: 10px; }}
  .corr ul {{ margin: 6px 0 0; padding-left: 18px; font-size: 13px; }}
  .narrative {{ font-size: 15px; line-height: 1.55; background: #eef5fb; border-left: 4px solid var(--cyan);
               padding: 12px 14px; border-radius: 0 8px 8px 0; margin: 10px 0; }}
  .action {{ font-size: 14px; }}
  .action .lbl {{ display: block; margin-bottom: 2px; }}
  .empty {{ background: #fff; padding: 30px; border-radius: 12px; text-align: center; color: #5a6b7b; }}
  footer {{ padding: 16px 32px 30px; color: #5a6b7b; font-size: 12px; }}
</style></head>
<body>
  <header>
    <h1>{title}</h1>
    <div class="sub">Periods scanned: {periods} &nbsp;|&nbsp; threshold &plusmn;{threshold:.0%} &nbsp;|&nbsp; {src_label}</div>
  </header>
  <section class="kpis">
    <div class="kpi"><div class="n">{total}</div><div class="l">Findings</div></div>
    <div class="kpi"><div class="n">{unfavorable}</div><div class="l">Unfavorable</div></div>
    <div class="kpi"><div class="n">{favorable}</div><div class="l">Favorable</div></div>
    <div class="kpi"><div class="n">{paging}</div><div class="l">Paging now</div></div>
    <div class="kpi" style="border-left-color: var(--mid); min-width: 220px;">
      <div class="n" style="font-size:15px; line-height:1.4; padding-top:4px;">{by_owner}</div>
      <div class="l">Routed to</div></div>
  </section>
  <main>{cards}</main>
  <footer>Generated by vara - Variance Analysis &amp; Root-Cause Agent. Math is deterministic; narrative phrasing only is model-assisted.</footer>
</body></html>""".format(
        title=html.escape(title),
        navy=NAVY,
        mid=MID,
        cyan=CYAN,
        pale=PALE,
        periods=html.escape(periods),
        threshold=result.threshold,
        src_label=src_label,
        total=digest["total_findings"],
        unfavorable=digest["unfavorable"],
        favorable=digest["favorable"],
        paging=digest["paging"],
        by_owner=by_owner,
        cards=cards,
    )


def write_html(result: ScanResult, path: str, title: str = "Variance Brief") -> None:
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(build_html(result, title=title))
