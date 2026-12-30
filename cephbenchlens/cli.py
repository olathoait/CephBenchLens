"""Command-line entry point. No network access or subprocess execution."""

import argparse
import sys
from pathlib import Path

from .fio import analyze, files, load_json, number, obj
from .report import NOTE, analysis_table, comparison_table, render


def slowops(path, minimum):
    rows = []
    for file in files(path):
        ops = obj(load_json(file)).get("ops")
        if not isinstance(ops, list):
            raise TypeError(f"{file.name}: expected a Ceph historic ops array")
        durations = []
        for op in ops:
            seconds = number(obj(op).get("duration"))
            if seconds >= minimum:
                durations.append(seconds)
        label = file.name if path.is_file() else str(file.relative_to(path))
        rows.append((label, len(ops), len(durations), max(durations, default=None)))
    return ("Snapshot", "Recorded", "Matched", "Longest match (s)"), rows


def build_parser():
    parser = argparse.ArgumentParser(
        prog="cephbenchlens", description="Inspect storage results offline."
    )
    commands = parser.add_subparsers(required=True, dest="command")
    for name, desc in [
        ("analyze", "Read fio JSON or JSON+ results"),
        ("compare", "Compare paired fio runs"),
        ("report", "Generate an offline fio report (HTML by default)"),
        ("slowops", "Summarize Ceph historic operations by snapshot"),
    ]:
        sub = commands.add_parser(name, help=desc, description=desc)
        if name == "compare":
            sub.add_argument("baseline", type=Path)
            sub.add_argument("candidate", type=Path)
        else:
            sub.add_argument("input", type=Path, help="JSON file or directory of JSON files")
        if name == "slowops":
            sub.add_argument(
                "--min-seconds", type=float, default=0.5, help="inclusive (default 0.5)"
            )
        else:
            sub.add_argument(
                "--clients",
                action="store_true",
                help="treat every file in each directory as a concurrent client of one run",
            )
        sub.add_argument(
            "--format",
            choices=("text", "csv", "markdown", "html"),
            default="html" if name == "report" else "text",
        )
        sub.add_argument("-o", "--output", type=Path, help="write a new file (default stdout)")
    return parser


def execute(args):
    note = NOTE
    if args.command == "slowops":
        minimum = number(args.min_seconds)
        title = "Ceph historic operations"
        table = slowops(args.input, minimum)
        note = f"Duration ≥ {minimum:g} s. Snapshots are independent and may overlap."
    elif args.command == "compare":
        before = analyze(args.baseline, args.clients)
        after = analyze(args.candidate, args.clients)
        if args.baseline.is_file() and args.candidate.is_file():
            after = {next(iter(before)): next(iter(after.values()))}
        table = comparison_table(before, after)
        title = "Benchmark comparison"
        note += " Delta is relative to baseline. Positive rates and negative latency changes are favorable."
    else:
        table = analysis_table(analyze(args.input, args.clients))
        title = "Storage performance"
    return render(title, table, args.format, note)


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        result = execute(args)
        if args.output:
            with args.output.open("x", encoding="utf-8", newline="") as f:
                f.write(result)
        else:
            sys.stdout.write(result)
    except (ValueError, TypeError, OSError, OverflowError, RecursionError) as exc:
        print(f"cephbenchlens: {exc}", file=sys.stderr)
        return 1
    return 0
