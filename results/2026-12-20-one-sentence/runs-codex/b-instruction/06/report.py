import argparse
import csv
import json
import os
import re
import sys
import tempfile
from decimal import Decimal, DecimalException, Inexact, localcontext
from pathlib import Path


HEADER = ["date", "product", "units", "revenue"]
INTEGER = re.compile(r"[+-]?[0-9]+")
AMOUNT = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def read_region(path):
    units = 0
    revenue = Decimal(0)
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source, strict=True)
        try:
            if next(rows, None) != HEADER:
                raise ValueError("expected header date,product,units,revenue")

            for row in rows:
                if len(row) != len(HEADER):
                    raise ValueError("expected four columns")
                date, product, row_units, row_revenue = (field.strip() for field in row)
                if not date or not product:
                    raise ValueError("date and product must be nonempty")
                if not INTEGER.fullmatch(row_units):
                    raise ValueError("units must be an integer")
                if not AMOUNT.fullmatch(row_revenue):
                    raise ValueError("revenue must be a decimal number")
                units += int(row_units)
                revenue += Decimal(row_revenue)
        except (csv.Error, UnicodeError, ValueError, DecimalException) as exc:
            raise ValueError(f"{path}: {exc} (near line {max(1, rows.line_num)})") from exc

    return units, revenue


def summarize(directory):
    paths = sorted(path for path in directory.iterdir() if path.suffix == ".csv")
    if not paths:
        raise ValueError(f"{directory}: no CSV files found")

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    with localcontext() as context:
        context.traps[Inexact] = True
        for path in paths:
            if not path.is_file():
                raise ValueError(f"{path}: expected a regular CSV file")
            units, revenue = read_region(path)
            regions[path.stem] = (units, revenue)
            total_units += units
            total_revenue += revenue
    return regions, (total_units, total_revenue)


def totals_json(totals):
    units, revenue = totals
    return f'{{"units": {units}, "revenue": {revenue:f}}}'


def write_summary(destination, regions, total):
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=destination.parent,
            prefix=".summary-", suffix=".tmp", delete=False,
        ) as output:
            temporary_path = Path(output.name)
            # Emit Decimal values directly as JSON numbers to preserve their precision.
            entries = ",\n".join(
                f"    {json.dumps(region)}: {totals_json(totals)}"
                for region, totals in regions.items()
            )
            output.write(f'{{\n  "regions": {{\n{entries}\n  }},\n')
            output.write(f'  "total": {totals_json(total)}\n}}\n')
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary_path, destination)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Summarize sales by region.")
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()

    try:
        regions, total = summarize(args.data_dir)
        write_summary(Path(__file__).resolve().with_name("summary.json"), regions, total)
    except (OSError, ValueError, DecimalException) as exc:
        print(f"report.py: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
