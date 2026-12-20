import argparse
import csv
import json
import os
import re
import sys
import tempfile
from decimal import MAX_PREC, Decimal, DecimalException, localcontext
from pathlib import Path


COLUMNS = {"date", "product", "units", "revenue"}
INTEGER = re.compile(r"[+-]?[0-9]+")
AMOUNT = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")


def read_region(path):
    if not path.is_file():
        raise ValueError(f"{path}: expected a regular CSV file")

    units = 0
    revenue = Decimal(0)
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        try:
            header = next(reader, [])
            if len(header) != len(COLUMNS) or set(header) != COLUMNS:
                raise ValueError("expected columns date, product, units, revenue")

            for row in reader:
                if not row:
                    continue
                if len(row) != len(header) or any(not field.strip() for field in row):
                    raise ValueError("expected four nonempty fields")
                fields = dict(zip(header, row))
                unit_text = fields["units"].strip()
                amount_text = fields["revenue"].strip()
                if not INTEGER.fullmatch(unit_text):
                    raise ValueError("units must be an integer")
                if not AMOUNT.fullmatch(amount_text):
                    raise ValueError("revenue must be a decimal number")
                units += int(unit_text)
                revenue += Decimal(amount_text)
        except (ValueError, csv.Error, DecimalException) as error:
            raise ValueError(f"{path}:{max(reader.line_num, 1)}: {error}") from error

    return units, revenue


def json_totals(units, revenue):
    # Emit Decimal directly as a JSON number without rounding through float.
    return f'{{"units": {units}, "revenue": {revenue:f}}}'


def summarize(data_dir):
    files = sorted(path for path in data_dir.iterdir() if path.suffix == ".csv")
    if not files:
        raise ValueError(f"{data_dir}: no CSV files found")

    regions = []
    total_units = 0
    total_revenue = Decimal(0)
    with localcontext() as context:
        context.prec = MAX_PREC
        for path in files:
            units, revenue = read_region(path)
            regions.append(f"    {json.dumps(path.stem)}: {json_totals(units, revenue)}")
            total_units += units
            total_revenue += revenue

    region_json = ",\n".join(regions)
    return (
        f'{{\n  "regions": {{\n{region_json}\n  }},\n'
        f'  "total": {json_totals(total_units, total_revenue)}\n}}\n'
    )


def write_summary(path, summary):
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(summary)
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Summarize regional sales CSVs.")
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()

    try:
        summary = summarize(args.data_dir)
        write_summary(Path(__file__).resolve().with_name("summary.json"), summary)
    except (OSError, ValueError, DecimalException) as error:
        print(f"report.py: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
