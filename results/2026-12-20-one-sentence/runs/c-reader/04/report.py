#!/usr/bin/env python3
"""Summarise per-region sales CSVs into summary.json, next to this script.

Usage: python3 report.py <data-dir>

The person reading summary.json sees neither the exit code nor the logs, so
every problem is stated in the file itself. A region that can't be read in full
gets null figures, and so does the total: a partial number is never shown as if
it were complete. Any problem also goes to stderr, with exit code 1.
"""
import csv
import json
import os
import re
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent / "summary.json"
COLUMNS = ["date", "product", "units", "revenue"]
# A missing file for one of these is reported. Other regions' files are
# included automatically; add them here to have their absence noticed too.
EXPECTED_REGIONS = {"north", "south", "west"}


def number(text, pattern, what):
    text = (text or "").strip()
    if not re.fullmatch(pattern, text, re.ASCII):
        raise ValueError(f"{what} is not a valid number: {text!r}")
    return Decimal(text)


def plain(value):
    return int(value) if value == value.to_integral_value() else float(value)


def read_region(path):
    units = revenue = Decimal(0)
    latest = None
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, strict=True)
        if reader.fieldnames != COLUMNS:
            raise ValueError(f"unexpected header: {reader.fieldnames}")
        for row in reader:
            try:
                if None in row or None in row.values():
                    raise ValueError("wrong number of columns")
                day = datetime.strptime(row["date"].strip(), "%Y-%m-%d").date()
                units += number(row["units"], r"-?\d+", "units")
                revenue += number(row["revenue"], r"-?\d+(\.\d+)?", "revenue")
            except ValueError as e:
                raise ValueError(f"line {reader.line_num}: {e}") from e
            latest = max(latest or day, day)
    if latest is None:
        raise ValueError("file contains no sales rows")
    return {
        "units": plain(units),
        "revenue": plain(revenue),
        "latest_sale": latest.isoformat(),
    }


def build(data_dir):
    regions, problems = {}, []
    paths = {
        p.stem: p
        for p in Path(data_dir).iterdir()
        if p.suffix.lower() == ".csv" and not p.name.startswith(".")
    }
    for name in sorted(EXPECTED_REGIONS | paths.keys()):
        try:
            if name not in paths:
                raise ValueError("no data file was found")
            regions[name] = read_region(paths[name])
        except (OSError, ValueError, csv.Error) as e:
            problems.append(f"{name}: {e}")
            regions[name] = {"units": None, "revenue": None, "latest_sale": None}
    return regions, problems


def main():
    try:
        if len(sys.argv) != 2:
            raise ValueError("usage: report.py <data-dir>")
        regions, problems = build(sys.argv[1])
    except Exception as e:  # must replace yesterday's file, whatever went wrong
        regions, problems = {}, [f"report could not be produced: {e}"]

    total = {"units": None, "revenue": None}
    if not problems:
        total = {
            key: plain(sum(Decimal(str(r[key])) for r in regions.values()))
            for key in total
        }

    summary = {
        "status": "INCOMPLETE - see problems" if problems else "ok",
        "problems": problems,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "total": total,
        "regions": regions,
    }
    # Write then rename, so the reader never opens a half-written file.
    tmp = OUTPUT.with_name(OUTPUT.name + ".tmp")
    tmp.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    os.replace(tmp, OUTPUT)

    for problem in problems:
        print(problem, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
