#!/usr/bin/env python3
"""Summarise regional sales CSVs into summary.json (written next to this script).

Usage: python3 report.py <data-dir>

Each <region>.csv must have the header date,product,units,revenue.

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

HEADER = ["date", "product", "units", "revenue"]
OUTPUT = Path(__file__).resolve().parent / "summary.json"

DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
UNITS = re.compile(r"[0-9]+")
REVENUE = re.compile(r"[0-9]+(\.[0-9]+)?")


def parse_row(row):
    """Return (units, revenue) for a data row, or raise ValueError."""
    if len(row) != len(HEADER):
        raise ValueError(f"expected {len(HEADER)} fields, got {len(row)}")
    date, product, units, revenue = (field.strip() for field in row)
    if not DATE.fullmatch(date):
        raise ValueError(f"bad date {date!r}")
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


def read_region(path):
    """Return (units, revenue, errors) for one CSV file."""
    units, revenue, errors = 0, Decimal(0), []
    try:
        # utf-8-sig also accepts files saved with a byte-order mark.
        with path.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f, strict=True)
            header = next(reader, None)
            if header is None:
                return units, revenue, [f"{path}: file is empty"]
            if [name.strip() for name in header] != HEADER:
                return units, revenue, [f"{path}: unexpected header {header!r}"]
            for row in reader:
                if not row:  # blank line
                    continue
                try:
                    row_units, row_revenue = parse_row(row)
                except ValueError as e:
                    errors.append(f"{path}:{reader.line_num}: {e}")
                else:
                    units += row_units
                    revenue += row_revenue
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        errors.append(f"{path}: cannot read: {e}")
    return units, revenue, errors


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


def fail(errors):
    for error in errors:
        print(f"report.py: {error}", file=sys.stderr)
    print("report.py: summary.json was not updated", file=sys.stderr)
    return 1


def main(argv):
    if len(argv) != 2:
        print("usage: python3 report.py <data-dir>", file=sys.stderr)
        return 2

    data_dir = Path(argv[1])
    try:
        paths = sorted(
            p for p in data_dir.iterdir()
            if p.suffix.lower() == ".csv" and not p.name.startswith(".")
        )
    except OSError as e:
        return fail([f"cannot read data directory: {e}"])
    if not paths:
        return fail([f"no CSV files in {data_dir}"])

    regions, errors = {}, []
    total_units, total_revenue = 0, Decimal(0)
    for path in paths:
        units, revenue, problems = read_region(path)
        errors.extend(problems)
        if path.stem in regions:
            errors.append(f"{path}: duplicate region {path.stem!r}")
        regions[path.stem] = entry(units, revenue)
        total_units += units
        total_revenue += revenue
    if errors:
        return fail(errors)

    summary = {"regions": regions, "total": entry(total_units, total_revenue)}
    try:
        write_atomically(
            OUTPUT, json.dumps(summary, indent=2, ensure_ascii=False) + "\n"
        )
    except OSError as e:
        return fail([f"cannot write {OUTPUT}: {e}"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
