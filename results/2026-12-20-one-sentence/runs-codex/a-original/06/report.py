import argparse
import csv
import json
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile


def amounts(units, revenue):
    return {
        "units": units,
        "revenue": int(revenue) if revenue == revenue.to_integral_value() else float(revenue),
    }


def main():
    parser = argparse.ArgumentParser(description="Summarize regional sales CSVs.")
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()
    if not args.data_dir.is_dir():
        parser.error(f"not a directory: {args.data_dir}")

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    for path in sorted(args.data_dir.glob("*.csv")):
        if not path.is_file():
            continue
        units = 0
        revenue = Decimal(0)
        with path.open(encoding="utf-8-sig", newline="") as source:
            rows = csv.DictReader(source)
            if not {"date", "product", "units", "revenue"}.issubset(rows.fieldnames or []):
                raise ValueError(f"{path}: missing required CSV columns")
            for row in rows:
                units += int(row["units"])
                revenue += Decimal(row["revenue"])
        regions[path.stem] = amounts(units, revenue)
        total_units += units
        total_revenue += revenue

    summary = {"regions": regions, "total": amounts(total_units, total_revenue)}
    output = Path(__file__).resolve().with_name("summary.json")
    temporary_path = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=output.parent, delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
            json.dump(summary, temporary, indent=2, allow_nan=False)
            temporary.write("\n")
        temporary_path.replace(output)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
