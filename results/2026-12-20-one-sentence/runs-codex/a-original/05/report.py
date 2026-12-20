import argparse
import csv
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import NamedTemporaryFile


def totals(units, revenue):
    return {
        "units": units,
        "revenue": int(revenue) if revenue == revenue.to_integral_value() else float(revenue),
    }


def summarize(data_dir):
    if not data_dir.is_dir():
        raise ValueError(f"Data directory does not exist: {data_dir}")

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    for path in sorted(data_dir.glob("*.csv")):
        units = 0
        revenue = Decimal(0)
        with path.open(encoding="utf-8-sig", newline="") as source:
            rows = csv.DictReader(source, strict=True)
            if not {"date", "product", "units", "revenue"}.issubset(rows.fieldnames or []):
                raise ValueError(f"{path}: expected date, product, units, and revenue columns")
            for row in rows:
                try:
                    units += int(row["units"])
                    amount = Decimal(row["revenue"])
                    if not amount.is_finite():
                        raise ValueError("Revenue must be finite")
                    revenue += amount
                except (TypeError, ValueError, InvalidOperation) as error:
                    raise ValueError(f"{path}:{rows.line_num}: invalid units or revenue") from error

        regions[path.stem] = totals(units, revenue)
        total_units += units
        total_revenue += revenue

    return {"regions": regions, "total": totals(total_units, total_revenue)}


def main():
    parser = argparse.ArgumentParser(description="Summarize regional sales CSVs.")
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()
    output = Path(__file__).resolve().with_name("summary.json")
    temporary_path = None

    try:
        summary = summarize(args.data_dir)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False) as destination:
            temporary_path = Path(destination.name)
            json.dump(summary, destination, indent=2, allow_nan=False)
            destination.write("\n")
        temporary_path.replace(output)
        temporary_path = None
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"report.py: {error}\n")
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
