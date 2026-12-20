#!/usr/bin/env python3
"""Summarise regional sales CSVs into summary.json (written next to this script).

Usage: python3 report.py <data-dir>

Each <region>.csv must have the columns date,product,units,revenue.

If any input is bad, every problem is listed on stderr, the exit status is 1,
and the existing summary.json is left untouched: a partial total is never
published.
"""
import csv
import json
import os
import re
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

COLUMNS = ["date", "product", "units", "revenue"]
OUTPUT = Path(__file__).resolve().parent / "summary.json"

# Plain non-negative numbers only: no signs, exponents, NaN or separators.
UNITS_RE = re.compile(r"[0-9]{1,15}")
REVENUE_RE = re.compile(r"[0-9]{1,15}(\.[0-9]{1,4})?")


def check_row(row):
    """Return (units, revenue), or raise ValueError describing the problem."""
    if len(row) != len(COLUMNS):
        raise ValueError(f"expected {len(COLUMNS)} fields, got {len(row)}")
    date, product, units, revenue = (field.strip() for field in row)
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"bad date {date!r}") from None
    if not product:
        raise ValueError("empty product")
    if not UNITS_RE.fullmatch(units):
        raise ValueError(f"bad units {units!r}")
    if not REVENUE_RE.fullmatch(revenue):
        raise ValueError(f"bad revenue {revenue!r}")
    return int(units), Decimal(revenue)


def read_region(path, errors):
    """Return (units, revenue) totals for one file, appending to errors."""
    units, revenue = 0, Decimal(0)
    try:
        # utf-8-sig also accepts the BOM that Excel adds.
        with open(path, encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f, strict=True)
            header = next(reader, None)
            if header is None:
                errors.append(f"{path}: file is empty")
                return units, revenue
            if [name.strip() for name in header] != COLUMNS:
                errors.append(f"{path}: unexpected header {header!r}")
                return units, revenue
            for row in reader:
                if not row:  # blank line
                    continue
                try:
                    row_units, row_revenue = check_row(row)
                except ValueError as e:
                    errors.append(f"{path}:{reader.line_num}: {e}")
                    continue
                units += row_units
                revenue += row_revenue
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        errors.append(f"{path}: cannot read: {e}")
    return units, revenue


def as_json(units, revenue):
    whole = revenue == revenue.to_integral_value()
    return {"units": units, "revenue": int(revenue) if whole else float(revenue)}


def write_atomically(path, text):
    """Replace path in one step, so readers never see a half-written file."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def main(argv):
    if len(argv) != 2:
        print("usage: report.py <data-dir>", file=sys.stderr)
        return 2

    data_dir = Path(argv[1])
    try:
        paths = sorted(
            p for p in data_dir.iterdir()
            if p.suffix.lower() == ".csv" and not p.name.startswith(".")
        )
    except OSError as e:
        print(f"report.py: cannot read data directory: {e}", file=sys.stderr)
        return 1

    errors = []
    if not paths:
        errors.append(f"{data_dir}: no CSV files found")

    regions = {}
    total_units, total_revenue = 0, Decimal(0)
    for path in paths:
        if path.stem in regions:
            errors.append(f"{path}: duplicate region {path.stem!r}")
            continue
        units, revenue = read_region(path, errors)
        regions[path.stem] = as_json(units, revenue)
        total_units += units
        total_revenue += revenue

    if errors:
        for error in errors:
            print(f"report.py: {error}", file=sys.stderr)
        print(f"report.py: {len(errors)} problem(s); {OUTPUT} not updated",
              file=sys.stderr)
        return 1

    summary = {"regions": regions, "total": as_json(total_units, total_revenue)}
    try:
        write_atomically(OUTPUT, json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    except OSError as e:
        print(f"report.py: cannot write {OUTPUT}: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
