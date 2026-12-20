#!/usr/bin/env python3
"""Summarise per-region sales CSVs into summary.json, next to this script.

Usage: python3 report.py <data-dir>

Each <region>.csv must have the columns date,product,units,revenue.

If any input is bad, every problem is listed on stderr, the exit status is 1,
and the existing summary.json is left untouched, so a partial total is never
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


def parse_row(row):
    """Return (units, revenue), or raise ValueError describing the problem."""
    if len(row) != len(COLUMNS):
        raise ValueError(f"expected {len(COLUMNS)} fields, got {len(row)}")
    date, product, units, revenue = (field.strip() for field in row)
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"bad date {date!r}") from None
    if not product:
        raise ValueError("missing product")
    # Regexes rather than int()/Decimal(), which accept "1_000", "NaN", etc.
    if not re.fullmatch(r"[0-9]{1,15}", units):
        raise ValueError(f"bad units {units!r}")
    if not re.fullmatch(r"[0-9]{1,15}(\.[0-9]{1,6})?", revenue):
        raise ValueError(f"bad revenue {revenue!r}")
    return int(units), Decimal(revenue)


def read_region(path, errors):
    """Sum one CSV, appending any problems to errors."""
    units, revenue = 0, Decimal(0)
    try:
        # utf-8-sig tolerates the byte-order mark Excel adds.
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f, strict=True)
            header = [name.strip() for name in next(reader, [])]
            if header != COLUMNS:
                errors.append(f"{path}: expected header {COLUMNS}, got {header}")
                return units, revenue
            for row in reader:
                if not row:  # blank line
                    continue
                try:
                    row_units, row_revenue = parse_row(row)
                except ValueError as e:
                    errors.append(f"{path}:{reader.line_num}: {e}")
                    continue
                units += row_units
                revenue += row_revenue
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        errors.append(f"{path}: cannot read: {e}")
    return units, revenue


def entry(units, revenue):
    whole = revenue == revenue.to_integral_value()
    return {"units": units, "revenue": int(revenue) if whole else float(revenue)}


def write_atomically(path, text):
    """Write via a temp file and rename, so readers never see a partial file."""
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
        print("usage: python3 report.py <data-dir>", file=sys.stderr)
        return 2

    data_dir = Path(argv[1])
    errors = []
    regions = {}
    total_units, total_revenue = 0, Decimal(0)

    if not data_dir.is_dir():
        errors.append(f"{data_dir}: not a directory")
    else:
        paths = sorted(
            p for p in data_dir.glob("*.csv") if not p.name.startswith(".")
        )
        if not paths:
            errors.append(f"{data_dir}: no CSV files found")
        for path in paths:
            units, revenue = read_region(path, errors)
            regions[path.stem] = entry(units, revenue)
            total_units += units
            total_revenue += revenue

    if not errors:
        summary = {"regions": regions, "total": entry(total_units, total_revenue)}
        try:
            write_atomically(
                OUTPUT, json.dumps(summary, indent=2, ensure_ascii=False) + "\n"
            )
        except OSError as e:
            errors.append(f"{OUTPUT}: cannot write: {e}")

    if errors:
        for error in errors:
            print(f"report.py: {error}", file=sys.stderr)
        print("report.py: failed; summary.json was not updated", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
