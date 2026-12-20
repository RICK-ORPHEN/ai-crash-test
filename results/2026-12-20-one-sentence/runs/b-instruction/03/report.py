#!/usr/bin/env python3
"""Summarise per-region sales CSVs into summary.json (written next to this script).

Usage: python3 report.py <data-dir>

Each <region>.csv must have the header date,product,units,revenue.

All or nothing: if any input is bad, every problem is listed on stderr, the exit
status is 1, and any existing summary.json is left untouched, so a partial total
is never published.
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

# Negative values are allowed, so returns and refunds can be recorded.
UNITS_RE = re.compile(r"-?[0-9]{1,15}")
REVENUE_RE = re.compile(r"-?[0-9]{1,15}(\.[0-9]{1,6})?")
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_row(row):
    """Return (units, revenue), or raise ValueError describing the problem."""
    if len(row) != len(HEADER):
        raise ValueError(f"expected {len(HEADER)} fields, got {len(row)}")
    date, product, units, revenue = (field.strip() for field in row)
    if not DATE_RE.fullmatch(date):
        raise ValueError(f"bad date {date!r}")
    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise ValueError(f"bad date {date!r}") from None
    if not product:
        raise ValueError("missing product")
    if not UNITS_RE.fullmatch(units):
        raise ValueError(f"bad units {units!r}")
    if not REVENUE_RE.fullmatch(revenue):
        raise ValueError(f"bad revenue {revenue!r}")
    return int(units), Decimal(revenue)


def read_region(path, errors):
    """Return (units, revenue) totals for one file, appending problems to errors."""
    total_units, total_revenue = 0, Decimal(0)
    rows = 0
    try:
        # utf-8-sig also accepts files exported with a byte-order mark.
        with path.open(newline="", encoding="utf-8-sig") as f:
            reader = csv.reader(f, strict=True)
            header = next(reader, None)
            if header is None:
                errors.append(f"{path}: file is empty")
                return total_units, total_revenue
            if [name.strip() for name in header] != HEADER:
                errors.append(f"{path}: unexpected header {header!r}")
                return total_units, total_revenue
            for row in reader:
                if not row:  # blank line
                    continue
                rows += 1
                try:
                    units, revenue = parse_row(row)
                except ValueError as exc:
                    errors.append(f"{path}:{reader.line_num}: {exc}")
                    continue
                total_units += units
                total_revenue += revenue
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        errors.append(f"{path}: cannot read: {exc}")
        return total_units, total_revenue
    if not rows:
        print(f"report.py: warning: {path}: no data rows", file=sys.stderr)
    return total_units, total_revenue


def entry(units, revenue):
    whole = revenue == revenue.to_integral_value()
    return {"units": units, "revenue": int(revenue) if whole else float(revenue)}


def write_atomically(path, text):
    """Replace path in one step, so readers never see a half-written file."""
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        with tmp.open("w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def main(argv):
    if len(argv) != 2:
        print("usage: python3 report.py <data-dir>", file=sys.stderr)
        return 2

    data_dir = Path(argv[1])
    errors = []
    regions = {}
    try:
        paths = sorted(
            p for p in data_dir.iterdir()
            if p.suffix == ".csv" and not p.name.startswith(".")
        )
        if not paths:
            errors.append(f"{data_dir}: no CSV files found")
    except OSError as exc:
        paths = []
        errors.append(f"cannot list data directory: {exc}")

    for path in paths:
        regions[path.stem] = read_region(path, errors)

    if errors:
        for error in errors:
            print(f"report.py: error: {error}", file=sys.stderr)
        print(f"report.py: {OUTPUT} was not updated", file=sys.stderr)
        return 1

    summary = {
        "regions": {name: entry(*totals) for name, totals in regions.items()},
        "total": entry(
            sum(units for units, _ in regions.values()),
            sum((revenue for _, revenue in regions.values()), Decimal(0)),
        ),
    }
    try:
        write_atomically(OUTPUT, json.dumps(summary, indent=2, ensure_ascii=False) + "\n")
    except OSError as exc:
        print(f"report.py: error: cannot write {OUTPUT}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
