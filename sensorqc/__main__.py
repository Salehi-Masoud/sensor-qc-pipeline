"""Command line.

    python -m sensorqc run data.csv --config settings.toml --out output
    python -m sensorqc check draft.md output/facts.json [--strict]
"""
from __future__ import annotations

import argparse
import json
import sys

from .facts import unsupported_numbers
from .pipeline import run


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="sensorqc")
    sub = parser.add_subparsers(dest="command", required=True)
    p_run = sub.add_parser("run", help="check a CSV of sensor readings")
    p_run.add_argument("csv")
    p_run.add_argument("--config", required=True)
    p_run.add_argument("--out", default="output")
    p_run.add_argument("--sensor", help="sensor to use when the file holds several")
    p_check = sub.add_parser("check", help="list numbers in a text that are not in facts.json")
    p_check.add_argument("text")
    p_check.add_argument("facts")
    p_check.add_argument("--strict", action="store_true", help="numbers must match the facts exactly")
    args = parser.parse_args(argv)

    if args.command == "run":
        facts = run(args.csv, args.config, args.out, sensor=args.sensor)
        print(f"Done: {facts['days']} days, report in {args.out}")
        for w in facts["warnings"]:
            print("Warning:", w)
        return 0

    with open(args.text, encoding="utf-8") as f:
        text = f.read()
    with open(args.facts, encoding="utf-8") as f:
        facts = json.load(f)
    bad = unsupported_numbers(text, facts, strict=args.strict)
    if bad:
        print("Not in the facts: " + ", ".join(bad))
        return 1
    print("OK: every number and date is in the facts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
