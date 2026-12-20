#!/usr/bin/env python3
"""Aggregate regional sales CSVs into summary.json."""

import argparse
import csv
from datetime import date
from decimal import Decimal, Inexact, localcontext
import json
from pathlib import Path
import re
import sys
import tempfile


HEADER = ["date", "product", "units", "revenue"]
INTEGER = re.compile(r"[+-]?[0-9]+")
DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def read_region(path):
    units = 0
    revenue = Decimal(0)

    if not path.is_file():
        raise ValueError(f"{path}: expected a regular CSV file")

    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        try:
            if next(reader, None) != HEADER:
                raise ValueError(f"expected header {','.join(HEADER)}")

            for row in reader:
                if not row:
                    continue
                if len(row) != len(HEADER):
                    raise ValueError("expected four fields")
                sale_date, product, row_units, row_revenue = (
                    field.strip() for field in row
                )
                if date.fromisoformat(sale_date).isoformat() != sale_date:
                    raise ValueError("expected a date in YYYY-MM-DD format")
                if not product:
                    raise ValueError("product is blank")
                if not INTEGER.fullmatch(row_units):
                    raise ValueError("units must be an integer")
                if not DECIMAL.fullmatch(row_revenue):
                    raise ValueError("revenue must be a decimal number")
                units += int(row_units)
                revenue += Decimal(row_revenue)
        except Inexact as error:
            raise ValueError(
                f"{path}:{reader.line_num}: revenue exceeds 64-digit precision"
            ) from error
        except (csv.Error, ValueError) as error:
            raise ValueError(f"{path}:{max(1, reader.line_num)}: {error}") from error

    return units, revenue


def totals_json(totals):
    units, revenue = totals
    return f'{{"units": {units}, "revenue": {revenue:f}}}'


def write_summary(destination, regions, total):
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=destination.parent, delete=False
        ) as output:
            temporary_path = Path(output.name)
            output.write('{\n  "regions": {\n')
            output.write(
                ",\n".join(
                    f"    {json.dumps(region)}: {totals_json(totals)}"
                    for region, totals in regions.items()
                )
            )
            output.write(f'\n  }},\n  "total": {totals_json(total)}\n}}\n')
        temporary_path.replace(destination)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_dir", type=Path, help="directory of regional CSVs")
    args = parser.parse_args()

    try:
        paths = sorted(path for path in args.data_dir.iterdir() if path.suffix == ".csv")
        if not paths:
            raise ValueError(f"{args.data_dir}: no regional CSV files found")

        regions = {}
        total_units = 0
        total_revenue = Decimal(0)
        with localcontext() as context:
            context.prec = 64
            context.traps[Inexact] = True
            for path in paths:
                units, revenue = read_region(path)
                regions[path.stem] = (units, revenue)
                total_units += units
                total_revenue += revenue

        destination = Path(__file__).resolve().with_name("summary.json")
        write_summary(destination, regions, (total_units, total_revenue))
    except Inexact:
        print("report.py: total revenue exceeds 64-digit precision", file=sys.stderr)
        return 1
    except (OSError, ValueError) as error:
        print(f"report.py: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
