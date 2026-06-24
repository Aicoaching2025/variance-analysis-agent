"""vara CLI.

  python -m vara scan <data.csv> [options]      one full scan -> JSON + HTML brief
  python -m vara scan --config config.yaml       same, driven by a config file

Options:
  --threshold FLOAT   min |pct variance| to flag (default 0.05)
  --period STR        restrict to a period (repeatable), e.g. --period 2025-05
  --mode {auto,template,claude}  narrative source (default auto)
  --model STR         Claude model id (default claude-opus-4-8)
  --max-findings INT  cap the number of findings
  --json PATH         JSON output path (default reports/variance.json)
  --html PATH         HTML brief path (default reports/variance.html)
  --title STR         brief title

ASCII-only console output (Windows cp1252 friendly).
"""
from __future__ import annotations

import argparse
import os
import sys

from . import agent, ingest, report


def _load_config(path: str) -> dict:
    import yaml  # lazy: only needed when --config is used

    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh) or {}


def _build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="vara", description="Variance Analysis & Root-Cause Agent")
    sub = ap.add_subparsers(dest="command", required=True)

    s = sub.add_parser("scan", help="Run one variance scan and write a brief.")
    s.add_argument("data", nargs="?", help="Path to forecast-vs-actuals CSV/Parquet.")
    s.add_argument("--config", help="YAML config file (overrides CLI defaults).")
    s.add_argument("--threshold", type=float, default=0.05)
    s.add_argument("--period", action="append", dest="periods")
    s.add_argument("--mode", choices=["auto", "template", "claude"], default="auto")
    s.add_argument("--model", default=agent.DEFAULT_MODEL)
    s.add_argument("--max-findings", type=int, default=None)
    s.add_argument("--json", dest="json_path", default=os.path.join("reports", "variance.json"))
    s.add_argument("--html", dest="html_path", default=os.path.join("reports", "variance.html"))
    s.add_argument("--title", default="Variance Brief")
    return ap


def _run_scan(args: argparse.Namespace) -> int:
    cfg = _load_config(args.config) if args.config else {}

    data_path = args.data or cfg.get("data")
    if not data_path:
        print("ERROR: provide a data file (positional arg or 'data:' in config).")
        return 2

    threshold = cfg.get("threshold", args.threshold)
    periods = cfg.get("periods", args.periods)
    mode = cfg.get("mode", args.mode)
    model = cfg.get("model", args.model)
    max_findings = cfg.get("max_findings", args.max_findings)
    json_path = cfg.get("json", args.json_path)
    html_path = cfg.get("html", args.html_path)
    title = cfg.get("title", args.title)

    df, dims = ingest.load(data_path)
    print("Loaded {} rows; dimensions: {}".format(len(df), ", ".join(dims) or "(none)"))
    print("Scanning {} periods at threshold {:.0%} (mode={})...".format(
        len(ingest.available_periods(df)) if not periods else len(periods), threshold, mode
    ))

    result = agent.scan(
        df,
        dims,
        threshold=threshold,
        periods=periods,
        mode=mode,
        model=model,
        max_findings=max_findings,
    )

    digest = result.digest()
    print("\n=== VARIANCE DIGEST ===")
    print("Findings: {} ({} unfavorable, {} favorable)".format(
        digest["total_findings"], digest["unfavorable"], digest["favorable"]
    ))
    print("Paging now: {}".format(digest["paging"]))
    print("Routed to: {}".format(
        ", ".join("{}={}".format(k, v) for k, v in sorted(digest["by_owner"].items())) or "none"
    ))
    print("Narrative source: {}".format(digest["narrative_source"]))

    print("\nTop findings:")
    for f in result.findings[:5]:
        v = f.variance
        print("  [{:>8}] {} -> {} ({})".format(
            v.severity.upper(), v.headline(), f.routing.owner, f.routing.notify
        ))

    for p in (json_path, html_path):
        d = os.path.dirname(p)
        if d and not os.path.exists(d):
            os.makedirs(d, exist_ok=True)

    report.write_json(result, json_path)
    report.write_html(result, html_path, title=title)
    print("\nWrote {}".format(json_path))
    print("Wrote {}".format(html_path))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "scan":
        return _run_scan(args)
    parser.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
