#!/usr/bin/env python3
"""Summarise per-region sales CSVs into summary.json next to this script.

Usage: python3 report.py <data-dir>

Each <region>.csv needs the columns date,product,units,revenue. Any bad input
aborts with a non-zero exit and leaves the previous summary.json untouched.
"""
import csv
import json
import os
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

REQUIRED = {"units", "revenue"}


def number(value):
    """Decimal -> int when whole, else float, for JSON output."""
    return int(value) if value == value.to_integral_value() else float(value)


def read_region(path):
    units, revenue = 0, Decimal(0)
    # utf-8-sig also accepts files exported with a BOM (e.g. from Excel)
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = REQUIRED - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: missing column(s): {', '.join(sorted(missing))}")
        for row in reader:
            try:
                row_units = int(row["units"])
                row_revenue = Decimal(row["revenue"])
                if not row_revenue.is_finite():
                    raise ValueError
            except (TypeError, ValueError, InvalidOperation):
                raise ValueError(
                    f"{path}:{reader.line_num}: bad units/revenue: "
                    f"{row['units']!r}, {row['revenue']!r}"
                ) from None
            units += row_units
            revenue += row_revenue
    return units, revenue


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: report.py <data-dir>")
    data_dir = Path(sys.argv[1])
    out = Path(__file__).resolve().parent / "summary.json"

    try:
        paths = sorted(p for p in data_dir.iterdir() if p.suffix == ".csv")
        if not paths:
            raise ValueError(f"no .csv files in {data_dir}")
        regions = {p.stem: read_region(p) for p in paths}

        summary = {
            "regions": {
                name: {"units": units, "revenue": number(revenue)}
                for name, (units, revenue) in regions.items()
            },
            "total": {
                "units": sum(units for units, _ in regions.values()),
                "revenue": number(sum(revenue for _, revenue in regions.values())),
            },
        }

        # Write then rename, so readers never see a half-written file
        tmp = out.with_name(out.name + ".tmp")
        tmp.write_text(
            json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        os.replace(tmp, out)
    except (OSError, ValueError, csv.Error) as e:
        sys.exit(f"report.py: error: {e}")


if __name__ == "__main__":
    main()
