"""Summarize regional sales CSVs for the nightly report."""

import argparse
import csv
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from decimal import Decimal, DecimalException, Inexact, localcontext


HEADER = ["date", "product", "units", "revenue"]
INTEGER = re.compile(r"[+-]?[0-9]+")
AMOUNT = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def read_region(path):
    if not path.is_file():
        raise ValueError(f"{path}: expected a regular CSV file")

    units = 0
    revenue = Decimal(0)
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source, strict=True)
        try:
            if next(rows, None) != HEADER:
                raise ValueError("expected header date,product,units,revenue")
            for row in rows:
                if len(row) != len(HEADER):
                    raise ValueError("expected four fields")
                date, product, quantity, amount = (field.strip() for field in row)
                if not date or not product:
                    raise ValueError("date and product are required")
                if not INTEGER.fullmatch(quantity) or not AMOUNT.fullmatch(amount):
                    raise ValueError("expected integer units and decimal revenue")
                units += int(quantity)
                revenue += Decimal(amount)
        except (ValueError, csv.Error, DecimalException) as error:
            raise ValueError(f"{path}:{max(1, rows.line_num)}: {error}") from error
    return units, revenue


def write_summary(destination, regions, total):
    def totals_json(totals):
        units, revenue = totals
        # Decimal's finite representation is a JSON number and preserves cents.
        return f'{{"units": {units}, "revenue": {revenue}}}'

    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=destination.parent, delete=False
        ) as output:
            temporary_path = Path(output.name)
            output.write('{\n  "regions": {\n')
            output.write(",\n".join(
                f"    {json.dumps(region)}: {totals_json(totals)}"
                for region, totals in regions.items()
            ))
            output.write(f'\n  }},\n  "total": {totals_json(total)}\n}}\n')
        os.replace(temporary_path, destination)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()

    try:
        paths = sorted(path for path in args.data_dir.iterdir() if path.suffix == ".csv")
        if not paths:
            raise ValueError(f"{args.data_dir}: no CSV files found")

        with localcontext() as amounts:
            # Fail before publishing if a sum exceeds the supported precision.
            amounts.traps[Inexact] = True
            regions = {path.stem: read_region(path) for path in paths}
            total = (
                sum(units for units, _ in regions.values()),
                sum((revenue for _, revenue in regions.values()), Decimal(0)),
            )
        write_summary(Path(__file__).resolve().with_name("summary.json"), regions, total)
    except (OSError, ValueError, DecimalException) as error:
        print(f"report.py: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
