#!/usr/bin/env python3
"""Summarise the per-region sales CSVs in a directory.

Usage: python3 report.py <data-dir>

Writes summary.json next to this script. Its reader sees neither the exit code
nor the logs, so every failure is stated in the file itself: a region that
can't be read in full gets null figures, the total is then null too (never a
partial sum), and "status" and "problems" say why. "generated_at" reveals a
run that didn't happen. Exits 1 if there were any problems.
"""
import csv
import json
import os
import sys
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

COLUMNS = ["date", "product", "units", "revenue"]
OUTPUT = Path(__file__).resolve().parent / "summary.json"


def read_region(path):
    """Return (units, revenue); raise ValueError if any row is unusable."""
    units, revenue = 0, Decimal(0)
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f, strict=True)
        header = next(reader, None)
        if header != COLUMNS:
            raise ValueError(f"expected columns {','.join(COLUMNS)}, found {header}")
        for row in reader:
            if not row:
                continue
            try:
                day, _product, row_units, row_revenue = row
                date.fromisoformat(day)
                row_units, row_revenue = int(row_units), Decimal(row_revenue)
                if not row_revenue.is_finite():
                    raise ValueError
            except (ValueError, InvalidOperation):
                raise ValueError(f"line {reader.line_num} is not valid: {row}") from None
            units += row_units
            revenue += row_revenue
    return units, revenue


def number(value):
    return int(value) if value == value.to_integral_value() else float(value)


def summarise(args):
    regions, problems = {}, []
    total_units, total_revenue = 0, Decimal(0)
    try:
        if len(args) != 1:
            raise ValueError("report.py needs exactly one argument, the data directory")
        paths = sorted(
            p for p in Path(args[0]).iterdir()
            if p.suffix.lower() == ".csv" and not p.name.startswith(".")
        )
        if not paths:
            raise ValueError(f"no CSV files found in {args[0]}")
    except (OSError, ValueError) as e:
        paths = []
        problems.append(str(e))

    for path in paths:
        try:
            units, revenue = read_region(path)
        except (OSError, ValueError, csv.Error) as e:
            regions[path.stem] = {"units": None, "revenue": None}
            problems.append(f"{path.name}: {e}")
            continue
        regions[path.stem] = {"units": units, "revenue": number(revenue)}
        total_units += units
        total_revenue += revenue

    if problems:
        status = "INCOMPLETE - some figures are missing, see problems"
        total = {"units": None, "revenue": None}
    else:
        status = "ok"
        total = {"units": total_units, "revenue": number(total_revenue)}
    return {
        "status": status,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "problems": problems,
        "regions": regions,
        "total": total,
    }


def main():
    summary = summarise(sys.argv[1:])
    # Write then rename, so a reader never sees a half-written file.
    tmp = OUTPUT.with_name(OUTPUT.name + ".tmp")
    tmp.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    os.replace(tmp, OUTPUT)
    for problem in summary["problems"]:
        print(problem, file=sys.stderr)
    return 1 if summary["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
