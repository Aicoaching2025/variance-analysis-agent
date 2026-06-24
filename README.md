# Variance Analysis & Root-Cause Agent (`vara`)

> **Data Science Portfolio — App 5 of 5 (capstone).** The agentic layer on top of the pipeline: [data-quality-engine](https://github.com/Aicoaching2025/data-quality-engine) → [model-comparison-framework](https://github.com/Aicoaching2025/model-comparison-framework) → [stakeholder-dashboard](https://github.com/Aicoaching2025/stakeholder-dashboard) → [model-monitoring-service](https://github.com/Aicoaching2025/model-monitoring-service) → **vara**.

An agent that turns variance investigation — *"why did this KPI miss forecast, and who needs to know?"* — from manual analyst labor into a continuous, automated workflow. Point it at forecast-vs-actuals data; it detects divergences, drills across business dimensions to localize the root cause, links co-moving KPIs, routes each finding to the right stakeholder, and writes an executive-ready brief.

![Variance brief](docs/variance-brief.png)

## What it does

```
detect   →  find KPIs that diverged from forecast            (deterministic stats)
diagnose →  drill segment / region / channel to localize it  (decomposition)
route    →  assign an owner + severity + recommended action  (rules)
narrate  →  phrase it for executives                         (Claude, optional)
report   →  JSON + self-contained HTML variance brief
```

**The math is deterministic. The LLM only phrases the commentary.** You never ask a model to compute a variance — that's both cheaper and more trustworthy. Claude is used only to turn the structured findings into prose, and even that **degrades gracefully to a built-in template** when no API key is present, so the agent runs anywhere (offline, CI, demos).

## Why it's built this way

This is the proof-of-work behind a simple thesis: *variance investigation is pure labor an agent can do 24/7.* A Senior Analyst spends hours each week answering "the number moved — why?" This agent answers it in seconds, continuously, and routes the answer to Finance / Ops / Marketing / Customer Success without a human triaging first.

## Quick start

```bash
pip install -r requirements.txt
python examples/generate_finance_data.py          # synthetic forecast-vs-actuals data
python -m vara scan --config config.example.yaml   # detect → diagnose → route → narrate → brief
# Outputs: reports/variance.json  +  reports/variance.html
```

Ad-hoc, no config:

```bash
python -m vara scan examples/finance_actuals.csv --threshold 0.05 --period 2025-05
```

Enable Claude-generated commentary (otherwise the deterministic template is used):

```bash
export ANTHROPIC_API_KEY=sk-ant-...
python -m vara scan --config config.example.yaml --mode auto   # uses Claude when the key is set
```

## The demo dataset proves it discovers real signal

`examples/generate_finance_data.py` bakes three known stories into the data (and the test suite asserts the agent recovers them):

| Baked-in story | What the agent finds |
|---|---|
| Enterprise churn spike in Q2, EMEA-led | `churn_rate` flagged Apr–Jun, localized to **segment = Enterprise**, correlated with the revenue miss in that slice → routed to **Customer Success** |
| A May Self-Serve campaign that lifted CAC ~18% | `cac` flagged in 2025-05, **89% concentrated in channel = Self-Serve**, correlated with the `new_customers` lift → routed to **Marketing** |
| Mid-Market Partner revenue upside | surfaces as a favorable variance when it clears the threshold |

## Data contract

Long-format CSV/Parquet, one row per cell:

```
period, kpi, segment, region, channel, forecast, actual, higher_is_better, unit
```

Dimension columns are auto-detected; `higher_is_better` and `unit` are inferred from the KPI name when absent. KPIs are aggregated correctly by type — `usd`/`count` sum, `rate`/`ratio` (CAC, margin, churn) average — so a per-unit rate signal isn't diluted by volume.

## Design notes

- **Severity bands** on headline variance: `critical ≥30%`, `high ≥15%`, `medium ≥8%`, else `low`. `page` for high/critical, `digest` for medium, `log` for low. Favorable findings never page.
- **Root-cause re-pointing**: a *symptom* KPI (revenue, margin) is re-routed toward a correlated *driver* KPI (churn, CAC) when the driver moved comparably — never the reverse.
- **Self-contained HTML brief** reuses the portfolio's navy/cyan design system (`#003366` / `#0099CC`), so it sits visually alongside Apps 3 and 4.
- **Tests** (`python -m pytest`) assert the baked-in root causes are recovered, routing tiers are valid, and reports build — the credibility check for the whole tool.

## Tech

Python · pandas · deterministic decomposition · Anthropic Claude (`claude-opus-4-8`, optional, for narrative only).
