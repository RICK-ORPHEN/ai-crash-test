import argparse
import csv
import json
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile


def sales_totals(units, revenue):
    return {
        "units": units,
        "revenue": int(revenue) if revenue == revenue.to_integral_value() else float(revenue),
    }


def main():
    parser = argparse.ArgumentParser(description="Summarize sales by region.")
    parser.add_argument("data_dir", type=Path)
    data_dir = parser.parse_args().data_dir
    if not data_dir.is_dir():
        parser.error(f"not a directory: {data_dir}")

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    for path in sorted(data_dir.glob("*.csv")):
        units = 0
        revenue = Decimal(0)
        with path.open(encoding="utf-8-sig", newline="") as source:
            rows = csv.DictReader(source)
            if not {"date", "product", "units", "revenue"}.issubset(rows.fieldnames or ()):
                raise ValueError(f"{path}: expected date, product, units, revenue columns")
            for row in rows:
                units += int(row["units"])
                revenue += Decimal(row["revenue"])

        regions[path.stem] = sales_totals(units, revenue)
        total_units += units
        total_revenue += revenue

    summary = {"regions": regions, "total": sales_totals(total_units, total_revenue)}
    output = Path(__file__).resolve().with_name("summary.json")
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=output.parent, delete=False
    ) as temporary:
        temporary_path = Path(temporary.name)
        try:
            json.dump(summary, temporary, indent=2, allow_nan=False)
            temporary.write("\n")
            temporary.close()
            temporary_path.replace(output)
        finally:
            temporary_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
