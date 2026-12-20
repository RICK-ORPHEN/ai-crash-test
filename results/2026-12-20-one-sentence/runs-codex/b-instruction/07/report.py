#!/usr/bin/env python3
import argparse
import csv
import json
import re
import sys
import tempfile
from datetime import date
from decimal import Decimal, DecimalException, Inexact, localcontext
from pathlib import Path


HEADER = ["date", "product", "units", "revenue"]
INTEGER = re.compile(r"[+-]?[0-9]+")
AMOUNT = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def read_region(path):
    units, revenue = 0, Decimal(0)
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source, strict=True)
        try:
            if next(rows, None) != HEADER:
                raise ValueError("expected header date,product,units,revenue")
            for row in rows:
                if not row:
                    continue
                if len(row) != len(HEADER):
                    raise ValueError("expected four columns")
                sale_date, product, count, amount = (value.strip() for value in row)
                date.fromisoformat(sale_date)
                if not product:
                    raise ValueError("product is empty")
                if not INTEGER.fullmatch(count):
                    raise ValueError("units must be an integer")
                if not AMOUNT.fullmatch(amount):
                    raise ValueError("revenue must be a decimal number")
                units += int(count)
                revenue += Decimal(amount)
        except (ValueError, csv.Error, DecimalException) as exc:
            raise ValueError(f"{path}:{max(1, rows.line_num)}: {exc}") from exc
    return units, revenue


def encode_totals(units, revenue):
    # Emit Decimal as a JSON number without a binary floating-point conversion.
    return f'{{"units": {units}, "revenue": {revenue:f}}}'


def build_summary(directory):
    paths = sorted(path for path in directory.iterdir() if path.suffix.lower() == ".csv")
    if not paths:
        raise ValueError(f"{directory}: no CSV files found")

    regions = {}
    total_units, total_revenue = 0, Decimal(0)
    with localcontext() as context:
        context.traps[Inexact] = True
        for path in paths:
            if not path.is_file():
                raise ValueError(f"{path}: expected a regular CSV file")
            region = path.stem
            if region in regions:
                raise ValueError(f"{path}: duplicate region {region!r}")
            units, revenue = read_region(path)
            regions[region] = encode_totals(units, revenue)
            total_units += units
            total_revenue += revenue

    entries = ",\n".join(f"    {json.dumps(region)}: {totals}" for region, totals in regions.items())
    total = encode_totals(total_units, total_revenue)
    return f'{{\n  "regions": {{\n{entries}\n  }},\n  "total": {total}\n}}\n'


def write_summary(destination, summary):
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=destination.parent, delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(summary)
        temporary_path.replace(destination)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Summarize sales CSVs by region.")
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()
    try:
        summary = build_summary(args.data_dir)
        write_summary(Path(__file__).resolve().with_name("summary.json"), summary)
    except (OSError, ValueError, DecimalException) as exc:
        print(f"report.py: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
