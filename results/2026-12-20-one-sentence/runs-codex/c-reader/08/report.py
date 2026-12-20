import csv
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import TemporaryDirectory


OUTPUT = Path(__file__).resolve().with_name("summary.json")
FIELDS = {"date", "product", "units", "revenue"}


def read_region(path):
    units = 0
    revenue = Decimal(0)
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source, strict=True)
        try:
            header = next(rows, [])
            if len(header) != len(FIELDS) or set(header) != FIELDS:
                raise ValueError("expected columns date, product, units, revenue")
            units_column = header.index("units")
            revenue_column = header.index("revenue")
            for row in rows:
                if not row:
                    continue
                if len(row) != len(header) or any(not value.strip() for value in row):
                    raise ValueError("expected four nonempty fields")
                units += int(row[units_column])
                amount = Decimal(row[revenue_column])
                if not amount.is_finite():
                    raise ValueError("revenue must be finite")
                revenue += amount
        except (csv.Error, ValueError, InvalidOperation) as exc:
            raise ValueError(f"{path.name}, line {rows.line_num or 1}: {exc}") from exc
    return units, revenue


def totals(units, revenue):
    if revenue == revenue.to_integral_value():
        revenue = int(revenue)
    else:
        revenue = float(revenue)
    return {"units": units, "revenue": revenue}


def summarize(directory):
    paths = sorted(path for path in directory.iterdir() if path.suffix == ".csv")
    if not paths:
        raise ValueError(f"no CSV files found in {directory}")

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    for path in paths:
        units, revenue = read_region(path)
        regions[path.stem] = totals(units, revenue)
        total_units += units
        total_revenue += revenue
    return {"status": "ok", "regions": regions, "total": totals(total_units, total_revenue)}


def write_report(report):
    with TemporaryDirectory(dir=OUTPUT.parent) as directory:
        temporary = Path(directory) / OUTPUT.name
        with temporary.open("w", encoding="utf-8") as destination:
            json.dump(report, destination, indent=2, allow_nan=False)
            destination.write("\n")
        temporary.replace(OUTPUT)


def main():
    try:
        if len(sys.argv) != 2:
            raise ValueError("usage: python3 report.py <data-dir>")
        report = summarize(Path(sys.argv[1]))
        # Check that all values can be published as JSON before writing the report.
        json.dumps(report, allow_nan=False)
    except (OSError, ValueError, ArithmeticError) as exc:
        report = {"status": "error", "error": str(exc)}

    report["generated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    write_report(report)
    if report["status"] == "error":
        print(report["error"], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
