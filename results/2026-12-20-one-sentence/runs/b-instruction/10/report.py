#!/usr/bin/env python3
"""Summarise regional sales CSVs into summary.json, next to this script.

Usage: python3 report.py <data-dir>

Each <region>.csv must have the header date,product,units,revenue.

All or nothing: if any input is bad, every problem is listed on stderr, the
exit status is 1, and the existing summary.json is left untouched.
"""

import csv
import json
import os
import re
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

HEADER = ["date", "product", "units", "revenue"]
OUTPUT = Path(__file__).resolve().parent / "summary.json"

# Plain non-negative numbers only: no signs, separators, exponents or NaN.
UNITS = re.compile(r"[0-9]{1,15}")
REVENUE = re.compile(r"[0-9]{1,15}(\.[0-9]{1,2})?")


def parse_row(row):
    """Return (units, revenue), or raise ValueError describing the problem."""
    if len(row) != len(HEADER):
        raise ValueError(f"expected {len(HEADER)} fields, got {len(row)}")
    date, product, units, revenue = (field.strip() for field in row)
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"bad date {date!r}") from None
    if not product:
        raise ValueError("empty product")
    if not UNITS.fullmatch(units):
        raise ValueError(f"bad units {units!r}")
    if not REVENUE.fullmatch(revenue):
        raise ValueError(f"bad revenue {revenue!r}")
    return int(units), Decimal(revenue)


def read_region(path, errors):
    """Return (units, revenue) totals for one file, appending to errors."""
    total_units, total_revenue = 0, Decimal(0)
    try:
        # utf-8-sig also accepts the BOM that Excel adds.
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f, strict=True)
            header = [field.strip() for field in next(reader, [])]
            if header != HEADER:
                errors.append(f"{path}: bad header {header!r}, expected {HEADER!r}")
                return total_units, total_revenue
            for row in reader:
                if not row:  # blank line
                    continue
                try:
                    units, revenue = parse_row(row)
                except ValueError as e:
                    errors.append(f"{path}:{reader.line_num}: {e}")
                    continue
                total_units += units
                total_revenue += revenue
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        errors.append(f"{path}: cannot read: {e}")
    return total_units, total_revenue


def as_json(units, revenue):
    whole = revenue == revenue.to_integral_value()
    return {"units": units, "revenue": int(revenue) if whole else float(revenue)}


def write_atomically(path, text):
    """Replace path in one step, so readers never see a partial file."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with tmp.open("w", encoding="utf-8") as f:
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
    for path in paths:
        if path.stem in regions:
            errors.append(f"{path}: duplicate region {path.stem!r}")
            continue
        regions[path.stem] = read_region(path, errors)

    if errors:
        for error in errors:
            print(f"report.py: {error}", file=sys.stderr)
        print(f"report.py: {len(errors)} problem(s); {OUTPUT} not updated",
              file=sys.stderr)
        return 1

    summary = {
        "regions": {name: as_json(*totals) for name, totals in regions.items()},
        "total": as_json(
            sum(units for units, _ in regions.values()),
            sum((revenue for _, revenue in regions.values()), Decimal(0)),
        ),
    }
    try:
        write_atomically(
            OUTPUT, json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    except OSError as e:
        print(f"report.py: cannot write {OUTPUT}: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
