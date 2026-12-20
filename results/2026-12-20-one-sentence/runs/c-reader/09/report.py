#!/usr/bin/env python3
"""Summarise per-region sales CSVs into summary.json, next to this script.

Usage: python3 report.py <data-dir>

The reader of summary.json sees neither the exit code nor the logs, so any
problem is stated in the file itself: a region that can't be read in full gets
null figures and an "error", and the total is null rather than silently short.
"""
import csv
import json
import os
import sys
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent / "summary.json"
COLUMNS = ["date", "product", "units", "revenue"]


def number(value):
    """Exact Decimal -> JSON number, keeping whole amounts as integers."""
    return int(value) if value == value.to_integral_value() else float(value)


def read_region(path):
    units, revenue = 0, Decimal(0)
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f, strict=True)
        header = next(reader, None)
        if header != COLUMNS:
            raise ValueError(f"expected header {','.join(COLUMNS)}, found {header}")
        for row in reader:
            if not row:
                continue
            where = f"line {reader.line_num}"
            if len(row) != len(COLUMNS):
                raise ValueError(f"{where}: expected {len(COLUMNS)} columns, found {len(row)}")
            try:
                row_units, row_revenue = int(row[2]), Decimal(row[3])
            except (ValueError, InvalidOperation):
                row_revenue = None
            if row_revenue is None or not row_revenue.is_finite():
                raise ValueError(f"{where}: bad units or revenue: {row[2]!r}, {row[3]!r}")
            units += row_units
            revenue += row_revenue
    return units, revenue


def build(data_dir):
    regions, problems = {}, []
    units, revenue = 0, Decimal(0)
    try:
        paths = sorted(p for p in Path(data_dir).iterdir() if p.suffix == ".csv")
        if not paths:
            problems.append(f"No CSV files found in {data_dir}")
    except OSError as e:
        paths = []
        problems.append(f"Cannot read data directory: {e}")

    for path in paths:
        try:
            region_units, region_revenue = read_region(path)
        except (OSError, ValueError, csv.Error) as e:
            regions[path.stem] = {"units": None, "revenue": None, "error": str(e)}
            problems.append(f"{path.name}: {e}")
            continue
        regions[path.stem] = {"units": region_units, "revenue": number(region_revenue)}
        units += region_units
        revenue += region_revenue

    total = {"units": units, "revenue": number(revenue)}
    if problems:
        total = {"units": None, "revenue": None}
    return {
        "status": "INCOMPLETE - see problems" if problems else "ok",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "problems": problems,
        "regions": regions,
        "total": total,
    }


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python3 report.py <data-dir>")
    summary = build(sys.argv[1])
    # Replace atomically so the reader never opens a half-written file.
    tmp = OUTPUT.with_name(OUTPUT.name + ".tmp")
    tmp.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, OUTPUT)
    for problem in summary["problems"]:
        print(problem, file=sys.stderr)
    return 1 if summary["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
