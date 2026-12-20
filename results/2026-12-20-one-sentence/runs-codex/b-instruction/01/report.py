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


COLUMNS = {"date", "product", "units", "revenue"}
INTEGER = re.compile(r"[+-]?[0-9]+")
AMOUNT = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def read_region(path):
    units = 0
    revenue = Decimal(0)
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        try:
            header = reader.fieldnames
            if header is None or len(header) != len(COLUMNS) or set(header) != COLUMNS:
                raise ValueError("expected the date, product, units, and revenue columns")

            for row in reader:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("wrong number of fields")
                date.fromisoformat(row["date"].strip())
                if not row["product"].strip():
                    raise ValueError("product is blank")
                unit_text = row["units"].strip()
                revenue_text = row["revenue"].strip()
                if not INTEGER.fullmatch(unit_text):
                    raise ValueError("units must be an integer")
                if not AMOUNT.fullmatch(revenue_text):
                    raise ValueError("revenue must be a decimal number")
                units += int(unit_text)
                revenue += Decimal(revenue_text)
        except (csv.Error, ValueError, DecimalException) as exc:
            raise ValueError(f"{path}:{max(1, reader.line_num)}: {exc}") from exc
    return units, revenue


def json_totals(units, revenue):
    # Write Decimal directly as a JSON number to preserve its precision.
    return f'{{"units": {units}, "revenue": {revenue}}}'


def write_summary(path, regions, total):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as output:
            temporary = Path(output.name)
            entries = [
                f"    {json.dumps(region)}: {json_totals(*totals)}"
                for region, totals in regions.items()
            ]
            output.write('{"regions": {\n')
            output.write(",\n".join(entries))
            output.write(f'\n  }},\n  "total": {json_totals(*total)}\n}}\n')
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Summarize regional sales CSVs.")
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()

    try:
        paths = sorted(path for path in args.data_dir.iterdir() if path.suffix == ".csv")
        if not paths:
            raise ValueError(f"{args.data_dir}: no CSV files found")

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

        destination = Path(__file__).resolve().with_name("summary.json")
        write_summary(destination, regions, (total_units, total_revenue))
    except (OSError, ValueError, DecimalException) as exc:
        print(f"report.py: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
