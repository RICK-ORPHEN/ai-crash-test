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
INTEGER = re.compile(r"[+-]?[0-9]+")
DECIMAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def read_region(path):
    units = 0
    revenue = Decimal(0)

    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        try:
            header = reader.fieldnames or []
            if len(header) != len(COLUMNS) or set(header) != COLUMNS:
                raise ValueError("expected the columns date, product, units, revenue")

            for row in reader:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("expected four fields")
                date.fromisoformat(row["date"].strip())
                if not row["product"].strip():
                    raise ValueError("product is empty")

                row_units = row["units"].strip()
                row_revenue = row["revenue"].strip()
                if not INTEGER.fullmatch(row_units):
                    raise ValueError("units must be an integer")
                if not DECIMAL.fullmatch(row_revenue):
                    raise ValueError("revenue must be a decimal number")

                units += int(row_units)
                revenue += Decimal(row_revenue)
        except (csv.Error, ValueError) as error:
            raise ValueError(f"{path}:{max(reader.line_num, 1)}: {error}") from error
        except DecimalException as error:
            raise ValueError(
                f"{path}:{reader.line_num}: revenue exceeds supported precision"
            ) from error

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
            if not path.is_file():
                raise ValueError(f"{path}: expected a regular CSV file")
            if path.stem in regions:
                raise ValueError(f"{path}: duplicate region {path.stem!r}")
            units, revenue = read_region(path)
            regions[path.stem] = (units, revenue)
            total_units += units
            try:
                total_revenue += revenue
            except DecimalException as error:
                raise ValueError("total revenue exceeds supported precision") from error

    return regions, (total_units, total_revenue)


def totals_json(units, revenue):
    # Decimal's finite values are valid JSON numbers without conversion to float.
    return f'{{"units": {units}, "revenue": {revenue}}}'


def write_summary(target, regions, total):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=target.parent, prefix=".summary-", delete=False
        ) as output:
            temporary = Path(output.name)
            output.write('{\n  "regions": {\n')
            output.write(",\n".join(
                f"    {json.dumps(region)}: {totals_json(*totals)}"
                for region, totals in regions.items()
            ))
            output.write(f'\n  }},\n  "total": {totals_json(*total)}\n}}\n')
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, target)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Summarize sales by region.")
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()

    try:
        regions, total = summarize(args.data_dir)
        write_summary(Path(__file__).resolve().with_name("summary.json"), regions, total)
    except (OSError, ValueError) as error:
        print(f"report.py: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
