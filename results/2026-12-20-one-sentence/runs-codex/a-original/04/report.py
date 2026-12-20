import argparse
import csv
import json
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile


def totals(units, revenue):
    return {
        "units": units,
        "revenue": int(revenue) if revenue == revenue.to_integral_value() else float(revenue),
    }


def main():
    parser = argparse.ArgumentParser(description="Summarize sales by region.")
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()
    if not args.data_dir.is_dir():
        parser.error(f"not a directory: {args.data_dir}")

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    for csv_path in sorted(args.data_dir.glob("*.csv")):
        units = 0
        revenue = Decimal(0)
        with csv_path.open(encoding="utf-8-sig", newline="") as source:
            for row in csv.DictReader(source):
                units += int(row["units"])
                revenue += Decimal(row["revenue"])
        regions[csv_path.stem] = totals(units, revenue)
        total_units += units
        total_revenue += revenue

    summary = {"regions": regions, "total": totals(total_units, total_revenue)}
    output = Path(__file__).resolve().with_name("summary.json")
    payload = json.dumps(summary, indent=2, allow_nan=False) + "\n"
    with NamedTemporaryFile(dir=output.parent, encoding="utf-8", mode="w", delete=False) as temporary:
        temporary_path = Path(temporary.name)
        try:
            temporary.write(payload)
            temporary.close()
            temporary_path.replace(output)
        finally:
            temporary_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
