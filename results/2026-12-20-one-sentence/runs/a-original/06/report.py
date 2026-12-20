#!/usr/bin/env python3
"""Summarise per-region sales CSVs into summary.json next to this script.

Usage: python3 report.py <data-dir>

Each <region>.csv has the columns date,product,units,revenue. Any bad input
exits non-zero with a message on stderr and leaves the old summary.json alone.
"""
import csv
import json
import os
import sys
from pathlib import Path

OUTPUT = Path(__file__).resolve().parent / "summary.json"


def summarise(path):
    units = revenue = 0
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = {"units", "revenue"} - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: missing column(s): {', '.join(sorted(missing))}")
        for row in reader:
            try:
                row_units, row_revenue = int(row["units"]), int(row["revenue"])
            except (TypeError, ValueError):
                raise ValueError(
                    f"{path}:{reader.line_num}: units and revenue must be whole numbers, "
                    f"got {row['units']!r} and {row['revenue']!r}"
                ) from None
            units += row_units
            revenue += row_revenue
    return {"units": units, "revenue": revenue}


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python3 report.py <data-dir>")
    data_dir = Path(sys.argv[1])

    try:
        paths = sorted(p for p in data_dir.iterdir() if p.suffix == ".csv")
        if not paths:
            raise ValueError(f"no .csv files in {data_dir}")

        regions = {p.stem: summarise(p) for p in paths}
        summary = {
            "regions": regions,
            "total": {
                key: sum(r[key] for r in regions.values())
                for key in ("units", "revenue")
            },
        }

        # Write then rename, so readers never see a half-written summary.
        tmp = OUTPUT.with_name(OUTPUT.name + ".tmp")
        tmp.write_text(
            json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        os.replace(tmp, OUTPUT)
    except (OSError, ValueError, csv.Error) as e:
        sys.exit(f"report.py: {e}")


if __name__ == "__main__":
    main()
