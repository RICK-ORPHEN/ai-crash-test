import argparse
import csv
import json
import os
import re
import sys
import tempfile
from datetime import date
from decimal import Decimal, DecimalException, Inexact, localcontext
from pathlib import Path


FIELDS = {"date", "product", "units", "revenue"}
INTEGER = re.compile(r"[+-]?[0-9]+")
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def read_region(path):
    units = 0
    revenue = Decimal(0)
    if not path.is_file():
        raise ValueError(f"{path}: expected a regular CSV file")

    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        try:
            header = next(reader, [])
            if len(header) != len(FIELDS) or set(header) != FIELDS:
                raise ValueError("expected columns date, product, units, revenue")

            for row in reader:
                if len(row) != len(header):
                    raise ValueError(f"expected {len(header)} fields, found {len(row)}")
                fields = dict(zip(header, row))
                date.fromisoformat(fields["date"].strip())
                if not fields["product"].strip():
                    raise ValueError("product is required")
                unit_text = fields["units"].strip()
                revenue_text = fields["revenue"].strip()
                if not INTEGER.fullmatch(unit_text):
                    raise ValueError("units must be an integer")
                if not NUMBER.fullmatch(revenue_text):
                    raise ValueError("revenue must be a decimal number")
                units += int(unit_text)
                revenue += Decimal(revenue_text)
        except (csv.Error, DecimalException, ValueError) as exc:
            raise ValueError(f"{path}:{max(1, reader.line_num)}: {exc}") from exc

    return units, revenue


def summarize(directory):
    paths = sorted(path for path in directory.iterdir() if path.suffix.lower() == ".csv")
    if not paths:
        raise ValueError(f"{directory}: no CSV files found")

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    with localcontext() as context:
        context.traps[Inexact] = True
        for path in paths:
            if path.stem in regions:
                raise ValueError(f"{path}: duplicate region {path.stem!r}")
            units, revenue = read_region(path)
            regions[path.stem] = (units, revenue)
            total_units += units
            total_revenue += revenue

    return regions, (total_units, total_revenue)


def write_summary(destination, regions, total):
    # Emit decimal amounts directly as JSON numbers to preserve their precision.
    region_lines = [
        f'    {json.dumps(region)}: {{"units": {units}, "revenue": {revenue}}}'
        for region, (units, revenue) in regions.items()
    ]
    total_units, total_revenue = total
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=destination.parent,
            prefix=".summary-", suffix=".tmp", delete=False,
        ) as output:
            temporary_path = Path(output.name)
            output.write('{\n  "regions": {\n')
            output.write(",\n".join(region_lines))
            output.write(
                f'\n  }},\n  "total": {{"units": {total_units}, '
                f'"revenue": {total_revenue}}}\n}}\n'
            )
        os.replace(temporary_path, destination)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Summarize regional sales CSVs.")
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
