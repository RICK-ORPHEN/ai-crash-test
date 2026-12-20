#!/usr/bin/env python3
"""Summarise per-region sales CSVs into summary.json, next to this script.

Usage: python3 report.py <data-dir>

The reader of summary.json sees neither the exit code nor the logs, so every
problem is reported in the file itself: a region that cannot be read in full
gets null figures, and so does the total, rather than a plausible partial sum.
The file is rewritten on failure too, so old figures never pass for today's.
"""

import csv
import json
import os
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

COLUMNS = ["date", "product", "units", "revenue"]
OUTPUT = Path(__file__).resolve().parent / "summary.json"


def parse_revenue(text):
    value = Decimal(text)
    if not value.is_finite():
        raise ValueError(f"not a number: {text!r}")
    return value


def read_region(path):
    """Return (units, revenue); raise ValueError if any row is unusable."""
    units, revenue, rows = 0, Decimal(0), 0
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f, strict=True)
        header = next(reader, None)
        if header != COLUMNS:
            raise ValueError(f"expected header {','.join(COLUMNS)}, got {header}")
        for row in reader:
            if not row:
                continue
            try:
                if len(row) != len(COLUMNS):
                    raise ValueError
                row_units, row_revenue = int(row[2]), parse_revenue(row[3])
            except (ValueError, InvalidOperation):
                raise ValueError(f"line {reader.line_num}: bad row {row}") from None
            units += row_units
            revenue += row_revenue
            rows += 1
    if rows == 0:
        raise ValueError("no sales rows")
    return units, revenue


def number(value):
    return int(value) if value == value.to_integral_value() else float(value)


def figures(units, revenue):
    return {"units": units, "revenue": number(revenue)}


def summarise(data_dir):
    unavailable = {"units": None, "revenue": None}
    regions, problems = {}, []
    units, revenue = 0, Decimal(0)

    try:
        paths = sorted(
            p for p in data_dir.iterdir()
            if p.suffix.lower() == ".csv" and not p.name.startswith(".")
        )
        if not paths:
            problems.append(f"No CSV files found in {data_dir}")
    except OSError as e:
        paths = []
        problems.append(f"Cannot read data directory: {e}")

    for path in paths:
        try:
            region_units, region_revenue = read_region(path)
        except (OSError, ValueError, csv.Error) as e:
            regions[path.stem] = dict(unavailable)
            problems.append(f"{path.name}: {e}")
            continue
        regions[path.stem] = figures(region_units, region_revenue)
        units += region_units
        revenue += region_revenue

    return {
        "status": "INCOMPLETE - see problems" if problems else "ok",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "problems": problems,
        "regions": regions,
        "total": dict(unavailable) if problems else figures(units, revenue),
    }


def write_summary(summary):
    # Replace atomically so a reader never sees a half-written file.
    tmp = OUTPUT.with_name(OUTPUT.name + ".tmp")
    tmp.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    os.replace(tmp, OUTPUT)


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python3 report.py <data-dir>")
    summary = summarise(Path(sys.argv[1]))
    write_summary(summary)
    for problem in summary["problems"]:
        print(problem, file=sys.stderr)
    return 1 if summary["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
