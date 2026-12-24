# SPDX-License-Identifier: MIT
# Author: Abu Samet Ibna Haque
"""Command line interface for handover-delay-guard."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from .core import Policy, audit_rows, read_csv, render_csv, render_text

STRICT_VERDICTS = {"OVERDUE_REFUND_DUE", "OVERDUE_WAITING", "CANCEL_REFUND_OVERDUE", "MISSING_DATA"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="handover-delay-guard",
        description="Offline plot/flat handover-delay, compensation and refund audit (EN/BN).",
    )
    parser.add_argument("csv", help="CSV file with one row per booked unit")
    parser.add_argument("--as-of", default=date.today().isoformat(), help="Audit date YYYY-MM-DD")
    parser.add_argument("--format", choices=["text", "json", "csv"], default="text")
    parser.add_argument("--lang", choices=["en", "bn"], default="en")
    parser.add_argument("--default-compensation-pct", type=float, default=15.0)
    parser.add_argument("--cancel-deduction-pct", type=float, default=10.0)
    parser.add_argument("--refund-deadline-months", type=int, default=6)
    parser.add_argument("--cancel-refund-months", type=int, default=3)
    parser.add_argument("--due-soon-days", type=int, default=90)
    parser.add_argument("--strict", action="store_true", help="Exit 1 if any strict verdict is present")
    parser.add_argument("--output", help="Write report to this file instead of stdout")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        as_of = date.fromisoformat(args.as_of)
    except ValueError:
        print(f"Invalid --as-of date: {args.as_of}", file=sys.stderr)
        return 2
    path = Path(args.csv)
    if not path.exists():
        print(f"File not found: {args.csv}", file=sys.stderr)
        return 2
    policy = Policy(
        default_compensation_pct=args.default_compensation_pct,
        cancel_deduction_pct=args.cancel_deduction_pct,
        refund_deadline_months=args.refund_deadline_months,
        cancel_refund_months=args.cancel_refund_months,
        due_soon_days=args.due_soon_days,
    )
    report = audit_rows(read_csv(path.read_text(encoding="utf-8-sig")), as_of, policy)
    if args.format == "json":
        output = json.dumps(report, ensure_ascii=False, indent=2)
    elif args.format == "csv":
        output = render_csv(report)
    else:
        output = render_text(report, lang=args.lang)
    if args.output:
        Path(args.output).write_text(output + "\n", encoding="utf-8")
    else:
        print(output)
    if args.strict and any(u["verdict"] in STRICT_VERDICTS for u in report["units"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
