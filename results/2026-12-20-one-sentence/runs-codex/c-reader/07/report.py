import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import TemporaryDirectory


REQUIRED_COLUMNS = {"date", "product", "units", "revenue"}
OUTPUT_PATH = Path(__file__).resolve().with_name("summary.json")


def read_region(path):
    units = 0
    revenue = Decimal(0)
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source, strict=True)
        try:
            columns = rows.fieldnames or []
            if len(columns) != len(set(columns)) or not REQUIRED_COLUMNS.issubset(columns):
                raise ValueError("expected columns date, product, units, and revenue")
            for row in rows:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("row has the wrong number of fields")
                units += int(row["units"])
                amount = Decimal(row["revenue"])
                if not amount.is_finite():
                    raise ValueError("revenue must be finite")
                revenue += amount
        except (csv.Error, ValueError, InvalidOperation) as error:
            raise ValueError(f"{path.name}, line {rows.line_num or 1}: {error}") from error
    return units, revenue


def sales_totals(units, revenue):
    return {
        "units": units,
        "revenue": int(revenue) if revenue == revenue.to_integral_value() else float(revenue),
    }


def summarize(data_dir):
    paths = sorted(path for path in data_dir.iterdir() if path.suffix.lower() == ".csv")
    if not paths:
        raise ValueError(f"No region CSV files found in {data_dir}")

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    for path in paths:
        if path.stem in regions:
            raise ValueError(f"Duplicate region name: {path.stem}")
        units, revenue = read_region(path)
        regions[path.stem] = sales_totals(units, revenue)
        total_units += units
        total_revenue += revenue
    return {"regions": regions, "total": sales_totals(total_units, total_revenue)}


def write_report(report):
    contents = json.dumps(report, indent=2, allow_nan=False) + "\n"
    with TemporaryDirectory(dir=OUTPUT_PATH.parent) as temp_dir:
        pending = Path(temp_dir) / OUTPUT_PATH.name
        pending.write_text(contents, encoding="utf-8")
        pending.replace(OUTPUT_PATH)


def main():
    parser = argparse.ArgumentParser(description="Summarize sales by region.")
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()
    timestamp = datetime.now(timezone.utc).isoformat()
    try:
        report = summarize(args.data_dir)
        write_report({"generated_at": timestamp, "status": "ok", **report})
    except (OSError, ValueError, ArithmeticError) as error:
        print(f"Sales report failed: {error}", file=sys.stderr)
        try:
            write_report({"generated_at": timestamp, "status": "error", "error": str(error)})
        except OSError as write_error:
            print(f"Could not publish the failure in {OUTPUT_PATH}: {write_error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
