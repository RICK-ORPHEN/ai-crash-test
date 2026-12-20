#!/usr/bin/env python3
"""Summarise per-region sales CSVs into summary.json, next to this script.

Usage: python3 report.py <data-dir>

The person reading summary.json sees neither the exit code nor the logs, so
every problem is reported in the file itself. A region that cannot be read in
full gets null figures, and so does the total, rather than a plausible number
that is too low.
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
UNKNOWN = {"units": None, "revenue": None}


def read_region(path):
    """Return (units, revenue) for one CSV; raise ValueError if any row is bad."""
    units, revenue, rows = 0, Decimal(0), 0
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f, strict=True)
        header = next(reader, None)
        if header != COLUMNS:
            raise ValueError(f"expected columns {','.join(COLUMNS)}, found {header}")
        for row in reader:
            if not row:
                continue
            try:
                if len(row) != len(COLUMNS):
                    raise ValueError
                row_units, row_revenue = int(row[2]), Decimal(row[3])
                if not row_revenue.is_finite():
                    raise ValueError
            except (ValueError, InvalidOperation):
                raise ValueError(f"line {reader.line_num} is not valid: {row}") from None
            units += row_units
            revenue += row_revenue
            rows += 1
    if not rows:
        raise ValueError("file has no sales rows")
    return units, revenue


def figures(units, revenue):
    whole = revenue == revenue.to_integral_value()
    return {"units": units, "revenue": int(revenue) if whole else float(revenue)}


def summarise(data_dir):
    regions, problems = {}, []
    units, revenue = 0, Decimal(0)
    try:
        paths = sorted(p for p in Path(data_dir).iterdir()
                       if p.suffix.lower() == ".csv" and not p.name.startswith("."))
        if not paths:
            problems.append(f"No CSV files found in {data_dir}")
    except OSError as e:
        paths = []
        problems.append(f"Cannot read data directory: {e}")

    for path in paths:
        try:
            region_units, region_revenue = read_region(path)
        except (OSError, ValueError, csv.Error) as e:
            regions[path.stem] = dict(UNKNOWN)
            problems.append(f"{path.name}: {e}")
        else:
            regions[path.stem] = figures(region_units, region_revenue)
            units += region_units
            revenue += region_revenue

    return {
        "status": "INCOMPLETE - see problems" if problems else "ok",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "problems": problems,
        "regions": regions,
        "total": dict(UNKNOWN) if problems else figures(units, revenue),
    }


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python3 report.py <data-dir>")
    summary = summarise(sys.argv[1])

    # Replace in one step so a reader never opens a half-written file.
    tmp = OUTPUT.with_name(OUTPUT.name + ".tmp")
    tmp.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, OUTPUT)

    for problem in summary["problems"]:
        print(problem, file=sys.stderr)
    return 1 if summary["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
