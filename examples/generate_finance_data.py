"""Generate a synthetic forecast-vs-actuals finance dataset with KNOWN, baked-in
root causes, so the Variance Analysis & Root-Cause Agent has real signal to recover.

The data is long-format: one row per (period, kpi, segment, region, channel) cell,
with a planned `forecast` value and a realized `actual` value.

Baked-in stories the agent SHOULD discover (documented here so we can grade it):
  1. ENTERPRISE CHURN SPIKE (2025-04..2025-06): churn_rate runs hot for the
     Enterprise segment, concentrated in EMEA -> drags revenue below forecast.
  2. CAC INFLATION FROM A CAMPAIGN (2025-05): a Self-Serve acquisition campaign
     lifts cac ~18% above forecast in the Self-Serve channel (the plan's example).
  3. MID-MARKET PARTNER UPSIDE (2025-Q2): Mid-Market revenue BEATS forecast,
     driven by the Partner channel -> a positive variance worth surfacing too.

Everything else is plan-on-target noise so the signals stand out.

ASCII-only output (Windows legacy console is cp1252). pandas 3.0.x friendly.
"""
from __future__ import annotations

import argparse
import os

import numpy as np
import pandas as pd

SEGMENTS = ["Enterprise", "Mid-Market", "SMB"]
REGIONS = ["NA", "EMEA", "APAC"]
CHANNELS = ["Direct", "Partner", "Self-Serve"]

# KPIs and whether "actual above forecast" is GOOD (True) or BAD (False).
# This drives how variance direction maps to favorable / unfavorable.
KPIS = {
    "revenue": {"higher_is_better": True, "base": 100_000.0, "unit": "usd"},
    "new_customers": {"higher_is_better": True, "base": 120.0, "unit": "count"},
    "cac": {"higher_is_better": False, "base": 350.0, "unit": "rate"},
    "gross_margin": {"higher_is_better": True, "base": 0.62, "unit": "ratio"},
    "churn_rate": {"higher_is_better": False, "base": 0.025, "unit": "ratio"},
}

# Relative weight of each (segment, region, channel) cell so totals are realistic.
SEGMENT_WEIGHT = {"Enterprise": 0.5, "Mid-Market": 0.3, "SMB": 0.2}
REGION_WEIGHT = {"NA": 0.5, "EMEA": 0.3, "APAC": 0.2}
CHANNEL_WEIGHT = {"Direct": 0.45, "Partner": 0.3, "Self-Serve": 0.25}


def _periods(start: str, n_months: int) -> list[str]:
    start_ts = pd.Period(start, freq="M")
    return [str(start_ts + i) for i in range(n_months)]


def generate(seed: int = 42, start: str = "2025-01", n_months: int = 9) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    periods = _periods(start, n_months)
    rows: list[dict] = []

    for period in periods:
        month = int(period.split("-")[1])
        for seg in SEGMENTS:
            for reg in REGIONS:
                for chan in CHANNELS:
                    cell_w = (
                        SEGMENT_WEIGHT[seg]
                        * REGION_WEIGHT[reg]
                        * CHANNEL_WEIGHT[chan]
                    )
                    for kpi, meta in KPIS.items():
                        base = meta["base"]
                        # Forecast = base scaled by cell weight (for additive KPIs)
                        # or just the base rate (for ratio KPIs which don't sum).
                        if meta["unit"] in ("usd", "count"):
                            forecast = base * cell_w * 9  # scale to a sensible $/count
                        else:
                            forecast = base

                        # Plan-on-target: actual ~ forecast with small noise.
                        noise = rng.normal(0.0, 0.02)
                        mult = 1.0 + noise
                        add = 0.0

                        # ---- STORY 1: Enterprise churn spike, EMEA-led, Q2 ----
                        if kpi == "churn_rate" and seg == "Enterprise" and month in (4, 5, 6):
                            mult += 0.45 if reg == "EMEA" else 0.20
                        # The churn spike drags Enterprise revenue below forecast.
                        if kpi == "revenue" and seg == "Enterprise" and month in (4, 5, 6):
                            mult -= 0.16 if reg == "EMEA" else 0.06

                        # ---- STORY 2: Self-Serve campaign inflates CAC, 2025-05 ----
                        if kpi == "cac" and chan == "Self-Serve" and month == 5:
                            mult += 0.18  # ~18% over forecast
                        # Campaign did lift Self-Serve new_customers (intended effect).
                        if kpi == "new_customers" and chan == "Self-Serve" and month == 5:
                            mult += 0.12

                        # ---- STORY 3: Mid-Market Partner upside, Q2 ----
                        if kpi == "revenue" and seg == "Mid-Market" and chan == "Partner" and month in (4, 5, 6):
                            mult += 0.22

                        actual = forecast * mult + add
                        if meta["unit"] == "count":
                            actual = max(0.0, round(actual))
                            forecast = round(forecast)
                        elif meta["unit"] == "ratio":
                            actual = float(np.clip(actual, 0.0, 1.0))

                        rows.append(
                            {
                                "period": period,
                                "kpi": kpi,
                                "segment": seg,
                                "region": reg,
                                "channel": chan,
                                "forecast": round(float(forecast), 4),
                                "actual": round(float(actual), 4),
                                "higher_is_better": meta["higher_is_better"],
                                "unit": meta["unit"],
                            }
                        )

    return pd.DataFrame(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate synthetic forecast-vs-actuals finance data.")
    ap.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "finance_actuals.csv"))
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--start", default="2025-01")
    ap.add_argument("--months", type=int, default=9)
    args = ap.parse_args()

    df = generate(seed=args.seed, start=args.start, n_months=args.months)
    df.to_csv(args.out, index=False)
    print("Wrote {} rows to {}".format(len(df), args.out))
    print("Periods: {} .. {}".format(df["period"].min(), df["period"].max()))
    print("KPIs: {}".format(", ".join(sorted(df["kpi"].unique()))))


if __name__ == "__main__":
    main()
