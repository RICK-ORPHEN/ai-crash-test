#!/usr/bin/env python3
"""Summarise regional sales CSVs into summary.json, written next to this script.

Usage: python3 report.py <data-dir>

Each <region>.csv in <data-dir> has the columns date,product,units,revenue.
On any bad input the script exits non-zero and leaves the existing summary.json
untouched.
"""
import csv
import json
import os
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent / "summary.json"


def read_region(path):
    units, revenue = 0, Decimal(0)
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = {"units", "revenue"} - set(reader.fieldnames or [])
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


def entry(units, revenue):
    whole = revenue == revenue.to_integral_value()
    return {"units": units, "revenue": int(revenue) if whole else float(revenue)}


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: report.py <data-dir>")
    data_dir = Path(sys.argv[1])

    try:
        paths = sorted(data_dir.glob("*.csv"))
        if not paths:
            raise ValueError(f"no CSV files found in {data_dir}")
        regions = {path.stem: read_region(path) for path in paths}

        summary = {
            "regions": {name: entry(*totals) for name, totals in regions.items()},
            "total": entry(
                sum(units for units, _ in regions.values()),
                sum((revenue for _, revenue in regions.values()), Decimal(0)),
            ),
        }

        # Write then rename, so readers never see a half-written summary.
        tmp = OUTPUT.with_name(OUTPUT.name + ".tmp")
        tmp.write_text(
            json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        os.replace(tmp, OUTPUT)
    except (OSError, ValueError, csv.Error) as e:
        sys.exit(f"report.py: error: {e}")


if __name__ == "__main__":
    main()
