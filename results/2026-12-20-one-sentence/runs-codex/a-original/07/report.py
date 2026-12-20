import argparse
import csv
import json
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile


def region_totals(path):
    units = 0
    revenue = Decimal(0)
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source)
        if not {"date", "product", "units", "revenue"}.issubset(rows.fieldnames or []):
            raise ValueError(f"{path}: expected date, product, units, and revenue columns")
        for row in rows:
            units += int(row["units"])
            revenue += Decimal(row["revenue"])
    return units, revenue


def totals_record(units, revenue):
    return {
        "units": units,
        "revenue": int(revenue) if revenue == revenue.to_integral_value() else float(revenue),
    }


def main():
    parser = argparse.ArgumentParser(description="Summarize sales by region.")
    parser.add_argument("data_dir", type=Path, metavar="data-dir")
    args = parser.parse_args()

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    for path in sorted(args.data_dir.iterdir()):
        if path.suffix != ".csv" or not path.is_file():
            continue
        units, revenue = region_totals(path)
        regions[path.stem] = totals_record(units, revenue)
        total_units += units
        total_revenue += revenue

    report = {"regions": regions, "total": totals_record(total_units, total_revenue)}
    output = Path(__file__).resolve().with_name("summary.json")
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=output.parent, delete=False
    ) as destination:
        temporary = Path(destination.name)
        try:
            json.dump(report, destination, indent=2, allow_nan=False)
            destination.write("\n")
            destination.close()
            temporary.replace(output)
        finally:
            temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
