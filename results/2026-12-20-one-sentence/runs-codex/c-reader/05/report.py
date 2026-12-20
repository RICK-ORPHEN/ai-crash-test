import csv
import json
import math
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import TemporaryDirectory


def read_region(path):
    units = 0
    revenue = Decimal(0)
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source, strict=True)
        try:
            if next(rows, None) != ["date", "product", "units", "revenue"]:
                raise ValueError("expected the header date,product,units,revenue")

            for row in rows:
                if not row:
                    continue
                if len(row) != 4:
                    raise ValueError("expected four columns")
                try:
                    row_units = int(row[2])
                    row_revenue = Decimal(row[3])
                except (ValueError, InvalidOperation) as error:
                    raise ValueError("invalid units or revenue") from error
                if not row_revenue.is_finite():
                    raise ValueError("revenue must be finite")
                units += row_units
                revenue += row_revenue
        except (csv.Error, ValueError) as error:
            raise ValueError(f"{path.name}, line {max(1, rows.line_num)}: {error}") from error

    return units, revenue


def amounts(units, revenue):
    if revenue == revenue.to_integral_value():
        return {"units": units, "revenue": int(revenue)}
    number = float(revenue)
    if not math.isfinite(number):
        raise ValueError("revenue is out of range for a JSON number")
    return {"units": units, "revenue": number}


def summarize(directory):
    paths = sorted(path for path in directory.iterdir() if path.suffix == ".csv")
    if not paths:
        raise ValueError(f"No CSV files found in {directory}")

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    for path in paths:
        units, revenue = read_region(path)
        regions[path.stem] = amounts(units, revenue)
        total_units += units
        total_revenue += revenue

    return {"regions": regions, "total": amounts(total_units, total_revenue)}


def main():
    destination = Path(__file__).resolve().with_name("summary.json")
    try:
        if len(sys.argv) != 2:
            raise ValueError("Usage: python3 report.py <data-dir>")
        report = {"status": "ok", **summarize(Path(sys.argv[1]))}
    except (OSError, ValueError, ArithmeticError) as error:
        report = {"status": "error", "error": str(error)}

    report["generated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with TemporaryDirectory(dir=destination.parent) as temp_dir:
        temporary = Path(temp_dir) / destination.name
        with temporary.open("w", encoding="utf-8") as output:
            json.dump(report, output, indent=2, allow_nan=False)
            output.write("\n")
        temporary.replace(destination)

    if report["status"] == "error":
        print(report["error"], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
