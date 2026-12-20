import argparse
import csv
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import NamedTemporaryFile


def read_region(path):
    units = 0
    revenue = Decimal(0)
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source)
        if not {"date", "product", "units", "revenue"}.issubset(rows.fieldnames or []):
            raise ValueError(f"{path}: expected date, product, units, and revenue columns")
        for row in rows:
            try:
                row_revenue = Decimal(row["revenue"])
                if not row_revenue.is_finite():
                    raise ValueError("revenue must be finite")
                units += int(row["units"])
                revenue += row_revenue
            except (InvalidOperation, TypeError, ValueError) as error:
                raise ValueError(f"{path}:{rows.line_num}: invalid units or revenue") from error
    return units, revenue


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
        parser.error(f"data directory does not exist: {args.data_dir}")

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    for path in sorted(args.data_dir.iterdir()):
        if path.suffix == ".csv" and path.is_file():
            units, revenue = read_region(path)
            regions[path.stem] = totals(units, revenue)
            total_units += units
            total_revenue += revenue

    summary = {"regions": regions, "total": totals(total_units, total_revenue)}
    output = Path(__file__).resolve().with_name("summary.json")
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False) as target:
        temporary_path = Path(target.name)
        try:
            json.dump(summary, target, indent=2, allow_nan=False)
            target.write("\n")
            target.close()
            temporary_path.replace(output)
        finally:
            temporary_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
