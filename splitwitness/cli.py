from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from fractions import Fraction
from importlib.resources import files
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import __version__
from .audit import Policy, audit_rows
from .report import console_summary, render_html


def records(stream, columns, side):
    reader = csv.reader(stream, strict=True)
    try:
        header = next(reader, [])
        if not header or any(not col for col in header) or len(set(header)) != len(header):
            raise ValueError(f"{side} CSV needs a header with nonempty, unique column names.")
        missing = [col for col in columns if col not in header]
        if missing:
            raise ValueError(f"{side} CSV missing columns: {', '.join(missing)}.")
        row_number = 0
        for row in reader:
            if not row:
                continue
            row_number += 1
            if len(row) != len(header):
                raise ValueError(f"{side} record {row_number}: expected {len(header)} fields, got {len(row)}.")
            yield dict(zip(header, row))
    except csv.Error as exc:
        raise ValueError(f"{side} CSV near physical line {reader.line_num}: {exc}") from exc


def write_report(path: Path, report: dict, demo: bool) -> None:
    suffix = path.suffix.lower()
    if suffix not in {".json", ".html"}:
        raise ValueError("Output filename must end in .html or .json.")
    payload = render_html(report, demo=demo) if suffix == ".html" else json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    tmp = None
    try:
        with NamedTemporaryFile("w", encoding="utf-8", newline="\n", dir=path.parent,
                                prefix=".splitwitness-", delete=False) as out:
            tmp = Path(out.name)
            out.write(payload)
        os.replace(tmp, path)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="splitwitness", description="Find the training rows behind evaluation split overlaps.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="action", required=True)
    audit = commands.add_parser("audit", help="Audit a pair of UTF-8 CSV files.")
    audit.add_argument("train", type=Path)
    audit.add_argument("test", type=Path)
    audit.add_argument("--key", action="append", default=[], metavar="COLUMN", help="Exact key column; repeat for a composite key. Defaults to the text column when present.")
    audit.add_argument("--text", metavar="COLUMN", help="Compare token sets from this text column.")
    audit.add_argument("--threshold", metavar="RATIO", help="Minimum Jaccard score, inclusive. Default 0.8.")
    audit.add_argument("--unit", choices=("word", "char3"), help="Text tokenization. Default word.")
    audit.add_argument("--group", metavar="COLUMN", help="Flag group identifiers shared across the splits.")
    audit.add_argument("--time", metavar="COLUMN", help="Require every evaluation time to follow every training time.")
    demo = commands.add_parser("demo", help="Audit the two bundled synthetic ticket datasets.")
    for sub in (audit, demo):
        sub.add_argument("--out", type=Path, help="Write a self-contained .html or machine-readable .json report.")
        sub.add_argument("--limit", type=int, default=25, help="Maximum retained witnesses per check. All records are scored.")
        sub.add_argument("--fail-on-findings", action="store_true", help="Exit 1 on findings or 2 on incomplete coverage without findings.")
    args = parser.parse_args(argv)
    try:
        csv.field_size_limit(64 * 1024 * 1024)
        is_demo = args.action == "demo"
        if is_demo:
            policy = Policy(text="summary", group="account", time="opened_at")
            sample = files("splitwitness").joinpath("sample")
            train, test = sample.joinpath("train.csv"), sample.joinpath("test.csv")
        else:
            if (args.threshold is not None or args.unit is not None) and not args.text:
                raise ValueError("--threshold and --unit require --text.")
            try:
                threshold = Fraction(args.threshold) if args.threshold is not None else Fraction(4, 5)
            except (ValueError, ZeroDivisionError):
                raise ValueError("Use a decimal or fraction for --threshold, for example 0.8 or 4/5.") from None
            policy = Policy(tuple(args.key), args.text, args.group, args.time, threshold, args.unit or "word")
            train, test = args.train, args.test
            if args.out and args.out.resolve() in (train.resolve(), test.resolve()):
                raise ValueError("Choose an output path distinct from both input files.")
        with train.open("r", encoding="utf-8-sig", newline="") as a, test.open("r", encoding="utf-8-sig", newline="") as b:
            result = audit_rows(records(a, policy.columns, "Training"), records(b, policy.columns, "Evaluation"), policy, limit=args.limit)
        if args.out:
            write_report(args.out, result, is_demo)
        print(console_summary(result))
        if args.out:
            print(f"Report written to {args.out}")
        if args.fail_on_findings:
            if result["flagged_rows"]:
                return 1
            if not result["coverage_complete"]:
                return 2
        return 0
    except (OSError, ValueError) as exc:
        print(f"splitwitness: {exc}", file=sys.stderr)
        return 2
