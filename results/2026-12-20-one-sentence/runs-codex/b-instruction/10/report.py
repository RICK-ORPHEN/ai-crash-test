import argparse
import csv
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from datetime import date
from decimal import Decimal, DecimalException, Inexact, localcontext


COLUMNS = {"date", "product", "units", "revenue"}
ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
INTEGER = re.compile(r"[+-]?[0-9]+")
AMOUNT = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def read_region(path):
    if not path.is_file():
        raise ValueError(f"{path}: expected a regular CSV file")

    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        try:
            header = next(reader, [])
            if len(header) != len(COLUMNS) or set(header) != COLUMNS:
                raise ValueError("expected columns date, product, units, revenue")

            units = 0
            revenue = Decimal(0)
            for fields in reader:
                if len(fields) != len(header):
                    raise ValueError("expected four fields")
                row = dict(zip(header, (field.strip() for field in fields)))
                if not ISO_DATE.fullmatch(row["date"]):
                    raise ValueError("expected date in YYYY-MM-DD format")
                date.fromisoformat(row["date"])
                if not row["product"]:
                    raise ValueError("product is empty")
                if not INTEGER.fullmatch(row["units"]):
                    raise ValueError("units must be an integer")
                if not AMOUNT.fullmatch(row["revenue"]):
                    raise ValueError("revenue must be a decimal number")
                units += int(row["units"])
                revenue += Decimal(row["revenue"])
        except (ValueError, csv.Error, DecimalException) as exc:
            raise ValueError(f"{path}:{reader.line_num or 1}: {exc}") from exc

    return units, revenue


def collect(directory):
    paths = sorted(path for path in directory.iterdir() if path.suffix == ".csv")
    if not paths:
        raise ValueError(f"{directory}: no CSV files found")

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    with localcontext() as context:
        context.prec = 50
        context.traps[Inexact] = True
        for path in paths:
            units, revenue = read_region(path)
            regions[path.stem] = (units, revenue)
            total_units += units
            total_revenue += revenue

    return regions, (total_units, total_revenue)


def format_amounts(amounts):
    units, revenue = amounts
    # Keep revenue a JSON number without converting it to binary floating point.
    return f'{{"units": {units}, "revenue": {revenue:f}}}'


def write_summary(destination, regions, total):
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=destination.parent,
            prefix=".summary-",
            suffix=".tmp",
            delete=False,
        ) as output:
            temporary_path = Path(output.name)
            output.write('{\n  "regions": {\n')
            output.write(",\n".join(
                f"    {json.dumps(region)}: {format_amounts(amounts)}"
                for region, amounts in regions.items()
            ))
            output.write(f'\n  }},\n  "total": {format_amounts(total)}\n}}\n')
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary_path, destination)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Summarize regional sales CSVs.")
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()
    try:
        regions, total = collect(args.data_dir)
        write_summary(Path(__file__).resolve().with_name("summary.json"), regions, total)
    except (OSError, ValueError, DecimalException) as exc:
        print(f"report.py: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
