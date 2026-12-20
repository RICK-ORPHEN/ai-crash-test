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
                row_units = int(row["units"])
                row_revenue = Decimal(row["revenue"])
                if not row_revenue.is_finite():
                    raise ValueError("revenue must be finite")
            except (InvalidOperation, TypeError, ValueError) as exc:
                raise ValueError(f"{path}:{rows.line_num}: invalid units or revenue") from exc
            units += row_units
            revenue += row_revenue
    return units, revenue


def amounts(units, revenue):
    if revenue == revenue.to_integral_value():
        return {"units": units, "revenue": int(revenue)}
    return {"units": units, "revenue": float(revenue)}


def write_summary(destination, summary):
    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=destination.parent, delete=False
        ) as output:
            temporary = Path(output.name)
            json.dump(summary, output, indent=2, allow_nan=False)
            output.write("\n")
        temporary.replace(destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Summarize regional sales CSVs.")
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    try:
        for path in sorted(args.data_dir.iterdir()):
            if path.suffix.lower() != ".csv" or not path.is_file():
                continue
            region = path.stem
            if region in regions:
                raise ValueError(f"duplicate region: {region}")
            units, revenue = read_region(path)
            regions[region] = amounts(units, revenue)
            total_units += units
            total_revenue += revenue
        write_summary(
            Path(__file__).resolve().with_name("summary.json"),
            {"regions": regions, "total": amounts(total_units, total_revenue)},
        )
    except (OSError, ValueError, csv.Error) as exc:
        parser.exit(1, f"report.py: {exc}\n")


if __name__ == "__main__":
    main()
