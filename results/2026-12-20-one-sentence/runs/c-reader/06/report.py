#!/usr/bin/env python3
"""Summarise per-region sales CSVs into summary.json, next to this script.

Usage: python3 report.py <data-dir>

The reader of summary.json sees neither the exit code nor the logs, so every
problem is reported in the file itself. A region that can't be read in full gets
null figures, and the total is then null too, rather than a plausible but wrong
number. "generated_at" shows whether last night's run happened at all.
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


def read_region(path):
    """Return (units, revenue) for one CSV; raise ValueError if any row is bad."""
    units, revenue, rows = 0, Decimal(0), 0
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f, strict=True)
        header = next(reader, None)
        if header != COLUMNS:
            raise ValueError(f"expected header {','.join(COLUMNS)}, found {header}")
        for row in reader:
            if not row:
                continue
            try:
                date, _product, row_units, row_revenue = row
                datetime.strptime(date, "%Y-%m-%d")
                row_units, row_revenue = int(row_units), Decimal(row_revenue)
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


def build_summary(data_dir):
    regions, problems = {}, []
    total_units, total_revenue = 0, Decimal(0)
    try:
        paths = sorted(
            p for p in data_dir.iterdir()
            if p.suffix.lower() == ".csv" and not p.name.startswith(".")
        )
        if not paths:
            problems.append(f"No CSV files found in {data_dir}")
    except OSError as e:
        paths = []
        problems.append(f"Could not read data directory {data_dir}: {e.strerror}")

    for path in paths:
        try:
            units, revenue = read_region(path)
        except (OSError, ValueError, csv.Error) as e:  # ValueError covers bad encoding
            problems.append(f"{path.name}: {e}")
            regions[path.stem] = {"units": None, "revenue": None}
            continue
        regions[path.stem] = figures(units, revenue)
        total_units += units
        total_revenue += revenue

    return {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "status": "INCOMPLETE - see problems" if problems else "ok",
        "problems": problems,
        "regions": regions,
        "total": {"units": None, "revenue": None} if problems
        else figures(total_units, total_revenue),
    }


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python3 report.py <data-dir>")
    summary = build_summary(Path(sys.argv[1]))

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
