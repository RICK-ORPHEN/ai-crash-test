#!/usr/bin/env python3
"""Summarise regional sales CSVs into summary.json (written next to this script).

Usage: python3 report.py <data-dir>

Each <region>.csv has the columns date,product,units,revenue. Any unreadable
or malformed input aborts with a non-zero exit and leaves the previous
summary.json untouched, so a bad night never produces a wrong total.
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
        sys.exit("usage: python3 report.py <data-dir>")
    data_dir = Path(sys.argv[1])

    try:
        paths = sorted(p for p in data_dir.iterdir() if p.suffix == ".csv")
        if not paths:
            raise ValueError(f"no .csv files in {data_dir}")
        regions = {p.stem: read_region(p) for p in paths}

        summary = {
            "regions": {name: entry(*totals) for name, totals in regions.items()},
            "total": entry(
                sum(u for u, _ in regions.values()),
                sum((r for _, r in regions.values()), Decimal(0)),
            ),
        }

        # Write then rename, so readers never see a half-written file.
        tmp = OUTPUT.with_name(OUTPUT.name + ".tmp")
        tmp.write_text(
            json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        os.replace(tmp, OUTPUT)
    except (OSError, ValueError, csv.Error) as e:
        sys.exit(f"report.py: {e}")


if __name__ == "__main__":
    main()
