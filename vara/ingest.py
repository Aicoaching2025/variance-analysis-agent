"""Load forecast-vs-actuals data into the canonical long-format frame.

Canonical columns (see examples/generate_finance_data.py):
  period, kpi, segment, region, channel, forecast, actual, higher_is_better, unit

We accept any CSV/Parquet with at least period/kpi/forecast/actual; dimension
columns are auto-detected from a known set, and higher_is_better / unit are
inferred from a KPI registry when absent. ASCII-only, pandas 3.0.x friendly.
"""
from __future__ import annotations

import os

import pandas as pd

DIMENSION_COLUMNS = ["segment", "region", "channel"]
REQUIRED = ["period", "kpi", "forecast", "actual"]

# Fallback registry for files that omit higher_is_better / unit.
# "cost"/"rate"-like KPIs are lower-is-better.
_LOWER_IS_BETTER_HINTS = ("cac", "cost", "churn", "expense", "spend", "defect")
_RATIO_HINTS = ("rate", "margin", "ratio", "pct", "percent")


def _infer_higher_is_better(kpi: str) -> bool:
    k = kpi.lower()
    return not any(h in k for h in _LOWER_IS_BETTER_HINTS)


def _infer_unit(kpi: str) -> str:
    k = kpi.lower()
    if any(h in k for h in _RATIO_HINTS):
        return "ratio"
    if "cac" in k or "cost per" in k:
        return "rate"  # per-unit dollar rate -- averaged, not summed
    if "customer" in k or "count" in k or "users" in k:
        return "count"
    return "usd"


def load(path: str) -> pd.DataFrame:
    """Load and validate a forecast-vs-actuals dataset."""
    if not os.path.exists(path):
        raise FileNotFoundError("Data file not found: {}".format(path))

    ext = os.path.splitext(path)[1].lower()
    if ext in (".parquet", ".pq"):
        df = pd.read_parquet(path)
    else:
        df = pd.read_csv(path)

    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(
            "Data missing required columns {}; found {}".format(missing, list(df.columns))
        )

    if "higher_is_better" not in df.columns:
        df["higher_is_better"] = df["kpi"].map(_infer_higher_is_better)
    else:
        # Normalize common truthy/falsey encodings to bool.
        df["higher_is_better"] = df["higher_is_better"].map(
            lambda v: str(v).strip().lower() in ("true", "1", "yes", "y", "t")
            if not isinstance(v, bool)
            else v
        )

    if "unit" not in df.columns:
        df["unit"] = df["kpi"].map(_infer_unit)

    df["forecast"] = pd.to_numeric(df["forecast"], errors="coerce")
    df["actual"] = pd.to_numeric(df["actual"], errors="coerce")
    df = df.dropna(subset=["forecast", "actual"]).reset_index(drop=True)

    present_dims = [c for c in DIMENSION_COLUMNS if c in df.columns]
    return df, present_dims


def available_periods(df: pd.DataFrame) -> list[str]:
    return sorted(df["period"].astype(str).unique())
