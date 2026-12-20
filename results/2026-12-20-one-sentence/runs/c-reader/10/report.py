#!/usr/bin/env python3
"""Summarise per-region sales CSVs into summary.json, next to this script.

Usage: python3 report.py <data-dir>

The reader of summary.json sees neither the exit code nor the logs, so any
problem is written into the file itself. A region that can't be read in full
gets null figures, and so does the total, rather than a plausible-looking
number that is too low.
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


def read_region(path):
    """Return (units, revenue) for one CSV; raise ValueError if any row is bad."""
    units, revenue, rows = 0, Decimal(0), 0
    with open(path, newline="", encoding="utf-8-sig") as f:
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
            rows += 1
    if not rows:
        raise ValueError("file has no sales rows")
    return units, revenue


def figures(units, revenue):
    if revenue is not None:
        revenue = int(revenue) if revenue == revenue.to_integral_value() else float(revenue)
    return {"units": units, "revenue": revenue}


def summarise(data_dir):
    regions, problems = {}, []
    total_units, total_revenue = 0, Decimal(0)
    try:
        paths = sorted(
            p for p in Path(data_dir).iterdir()
            if p.suffix.lower() == ".csv" and not p.name.startswith(".")
        )
        if not paths:
            problems.append(f"No CSV files found in {data_dir}")
    except OSError as e:
        paths = []
        problems.append(f"Could not read the data folder: {e}")

    for path in paths:
        try:
            units, revenue = read_region(path)
        except (OSError, ValueError, csv.Error) as e:
            problems.append(f"{path.name}: {e}")
            regions[path.stem] = figures(None, None)
            continue
        regions[path.stem] = figures(units, revenue)
        total_units += units
        total_revenue += revenue

    return {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "status": "INCOMPLETE - see problems" if problems else "ok",
        "problems": problems,
        "regions": regions,
        "total": figures(None, None) if problems else figures(total_units, total_revenue),
    }


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: report.py <data-dir>")
    summary = summarise(sys.argv[1])

    # Write then rename, so the reader never opens a half-written file.
    tmp = OUTPUT.with_name(OUTPUT.name + ".tmp")
    tmp.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, OUTPUT)

    for problem in summary["problems"]:
        print(problem, file=sys.stderr)
    return 1 if summary["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
