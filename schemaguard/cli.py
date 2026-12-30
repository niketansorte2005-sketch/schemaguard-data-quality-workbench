"""SchemaGuard command-line entry point."""
import argparse
from datetime import datetime, timezone
import math
from pathlib import Path
import sqlite3
import sys
from .schema import load_schema, strict_json
from .scan import scan_csv
from .profile import compare_profiles
from .report import atomic_write, json_report, html_report
from .history import record_run, recent_runs

def fraction(text):
    try:
        value = float(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected a number in [0,1]") from exc
    if not math.isfinite(value) or not 0 <= value <= 1:
        raise argparse.ArgumentTypeError("expected a number in [0,1]")
    return value

def nonnegative(text):
    try:
        value = int(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected a nonnegative integer") from exc
    if value < 0:
        raise argparse.ArgumentTypeError("expected a nonnegative integer")
    return value

def _common(p):
    p.add_argument("csv", type=Path)
    p.add_argument("--schema", type=Path, required=True)
    p.add_argument("--output", type=Path, help="write JSON report instead of standard output")
    p.add_argument("--html", type=Path, help="also write standalone HTML report")
    p.add_argument("--history", type=Path, help="append aggregate metrics to SQLite ledger")
    p.add_argument("--max-diagnostics", type=nonnegative, default=100)
    p.add_argument("--max-invalid-rate", type=fraction, default=0.0)
    p.add_argument("--allow-empty", action="store_true", help="do not fail gate on header-only CSV")

def _guard_paths(args):
    inputs = {args.csv.resolve(), args.schema.resolve()}
    if args.command == "compare":
        inputs.add(args.baseline.resolve())
    outputs = [p.resolve() for p in (args.output, args.html, args.history) if p]
    if len(set(outputs)) != len(outputs) or inputs.intersection(outputs):
        raise ValueError("output, HTML and history must be distinct and must not overwrite inputs")

def gate(scan, max_invalid_rate, allow_empty, drift=None, allow_drift=False):
    reasons = []
    rate = scan["invalid_row_rate"]
    if rate is None and not allow_empty:
        reasons.append("empty dataset")
    if rate is not None and rate > max_invalid_rate:
        reasons.append("invalid row rate exceeds limit")
    if drift and drift["flagged_count"] and not allow_drift:
        reasons.append("baseline drift detected")
    return {"passed": not reasons, "reasons": reasons, "max_invalid_rate": max_invalid_rate,
            "allow_empty": allow_empty, "allow_drift": allow_drift}

def main(argv=None):
    parser = argparse.ArgumentParser(prog="schemaguard",
        description="Local CSV schema validation, profiling and drift workbench")
    sub = parser.add_subparsers(dest="command", required=True)
    _common(sub.add_parser("validate", help="scan CSV; report violations and profiles"))
    baseline = sub.add_parser("baseline", help="capture a compatible scan for later comparisons")
    _common(baseline)
    compare = sub.add_parser("compare", help="scan CSV and compare with baseline profile")
    _common(compare)
    compare.add_argument("--baseline", type=Path, required=True)
    compare.add_argument("--rate-threshold", type=fraction, default=0.10)
    compare.add_argument("--mean-threshold", type=float, default=2.0)
    compare.add_argument("--category-threshold", type=fraction, default=0.20)
    compare.add_argument("--allow-drift", action="store_true")
    history = sub.add_parser("history", help="read recent aggregate runs")
    history.add_argument("database", type=Path)
    history.add_argument("--limit", type=int, default=20)
    args = parser.parse_args(argv)
    try:
        if args.command == "history":
            print(json_report({"runs": recent_runs(args.database, args.limit)}), end="")
            return 0
        _guard_paths(args)
        schema = load_schema(args.schema)
        scan = scan_csv(args.csv, schema, max_diagnostics=args.max_diagnostics)
        report = scan
        if args.command == "compare":
            base = strict_json(args.baseline)
            if not isinstance(base, dict):
                raise ValueError("baseline must be a JSON object")
            drift = compare_profiles(base, scan, rate_threshold=args.rate_threshold,
                mean_threshold=args.mean_threshold, category_threshold=args.category_threshold)
            report = {"report_version": 1, "kind": "comparison",
                      "created_at": datetime.now(timezone.utc).isoformat(), "current": scan,
                      "baseline_dataset": base.get("dataset"), "drift": drift}
            report["gate"] = gate(scan, args.max_invalid_rate, args.allow_empty, drift, args.allow_drift)
        else:
            report["gate"] = gate(scan, args.max_invalid_rate, args.allow_empty)
        rendered = json_report(report)
        if args.output:
            atomic_write(args.output, rendered)
        else:
            print(rendered, end="")
        if args.html:
            atomic_write(args.html, html_report(report))
        if args.history:
            record_run(args.history, report)
        return 0 if report["gate"]["passed"] else 1
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f"SchemaGuard: {exc}", file=sys.stderr)
        return 2
