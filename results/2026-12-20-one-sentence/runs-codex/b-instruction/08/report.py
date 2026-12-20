#!/usr/bin/env python3
import argparse
import csv
from datetime import date
from decimal import MAX_PREC, Decimal, localcontext
import json
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile


FIELDS = ["date", "product", "units", "revenue"]
UNITS = re.compile(r"[+-]?[0-9]+")
REVENUE = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def region_totals(path):
    units, revenue = 0, Decimal(0)
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source, strict=True)
        try:
            header = next(rows, None)
            if header is None or sorted(header) != sorted(FIELDS):
                raise ValueError("expected date, product, units, and revenue columns")
            for row in rows:
                if not row:
                    continue
                if len(row) != len(FIELDS):
                    raise ValueError("expected four fields")
                values = dict(zip(header, row))
                sale_date = values["date"].strip()
                if date.fromisoformat(sale_date).isoformat() != sale_date:
                    raise ValueError("expected a date in YYYY-MM-DD format")
                if not values["product"].strip():
                    raise ValueError("product is empty")
                unit_text = values["units"].strip()
                revenue_text = values["revenue"].strip()
                if not UNITS.fullmatch(unit_text):
                    raise ValueError("units must be an integer")
                if not REVENUE.fullmatch(revenue_text):
                    raise ValueError("revenue must be a decimal number")
                units += int(unit_text)
                revenue += Decimal(revenue_text)
        except (ValueError, csv.Error, ArithmeticError) as exc:
            raise ValueError(f"{path}:{max(1, rows.line_num)}: {exc}") from exc
    return units, revenue


def write_summary(destination, regions, total):
    def amounts(units, revenue):
        # Emit Decimal as a JSON number without converting through float.
        return f'{{"units": {units}, "revenue": {revenue:f}}}'

    temporary_path = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=destination.parent,
            prefix=".summary.", delete=False,
        ) as output:
            temporary_path = Path(output.name)
            output.write('{\n  "regions": {\n')
            output.write(",\n".join(
                f"    {json.dumps(region)}: {amounts(*totals)}"
                for region, totals in regions.items()
            ))
            output.write(f'\n  }},\n  "total": {amounts(*total)}\n}}\n')
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary_path, destination)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Summarize regional sales CSVs.")
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()

    try:
        files = sorted(path for path in args.data_dir.iterdir() if path.suffix == ".csv")
        if not files:
            raise ValueError(f"{args.data_dir}: no CSV files found")

        regions = {}
        with localcontext() as context:
            context.prec = MAX_PREC
            for path in files:
                if not path.is_file():
                    raise ValueError(f"{path}: expected a regular CSV file")
                regions[path.stem] = region_totals(path)
            total = (
                sum(units for units, _ in regions.values()),
                sum((revenue for _, revenue in regions.values()), Decimal(0)),
            )
        write_summary(Path(__file__).resolve().with_name("summary.json"), regions, total)
    except (OSError, ValueError, ArithmeticError) as exc:
        print(f"report.py: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
