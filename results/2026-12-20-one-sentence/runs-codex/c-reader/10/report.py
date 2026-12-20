import csv
import json
import math
import sys
from datetime import datetime, timezone
from decimal import Decimal, DecimalException
from pathlib import Path
from tempfile import TemporaryDirectory


FIELDS = {"date", "product", "units", "revenue"}
OUTPUT = Path(__file__).resolve().with_name("summary.json")


def read_region(path):
    units = 0
    revenue = Decimal(0)
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source, strict=True)
        try:
            header = next(rows, [])
            if len(header) != len(FIELDS) or set(header) != FIELDS:
                raise ValueError("expected date, product, units, and revenue columns")
            units_column = header.index("units")
            revenue_column = header.index("revenue")
            for row in rows:
                if not row:
                    continue
                if len(row) != len(header):
                    raise ValueError("wrong number of columns")
                row_units = int(row[units_column])
                row_revenue = Decimal(row[revenue_column])
                if not row_revenue.is_finite():
                    raise ValueError("revenue must be finite")
                units += row_units
                revenue += row_revenue
        except DecimalException as error:
            raise ValueError(f"{path.name}, line {rows.line_num}: invalid revenue") from error
        except (csv.Error, ValueError) as error:
            raise ValueError(f"{path.name}, line {rows.line_num}: {error}") from error
    return units, revenue


def amounts(units, revenue):
    if revenue == revenue.to_integral_value():
        return {"units": units, "revenue": int(revenue)}
    number = float(revenue)
    if not math.isfinite(number):
        raise ValueError("revenue is outside the supported JSON number range")
    return {"units": units, "revenue": number}


def summarize(directory):
    files = sorted(path for path in directory.iterdir() if path.suffix.lower() == ".csv")
    if not files:
        raise ValueError(f"No CSV files found in {directory}")

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    for path in files:
        if path.stem in regions:
            raise ValueError(f"Multiple CSV files for region {path.stem!r}")
        units, revenue = read_region(path)
        regions[path.stem] = amounts(units, revenue)
        total_units += units
        total_revenue += revenue
    return regions, amounts(total_units, total_revenue)


def publish(summary):
    content = json.dumps(summary, indent=2, allow_nan=False) + "\n"
    with TemporaryDirectory(dir=OUTPUT.parent) as directory:
        temporary = Path(directory) / OUTPUT.name
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(OUTPUT)


def main(args):
    summary = {"generated_at": datetime.now(timezone.utc).isoformat()}
    try:
        if len(args) != 1:
            raise ValueError("Usage: python3 report.py <data-dir>")
        regions, total = summarize(Path(args[0]))
        summary.update(status="ok", regions=regions, total=total)
        publish(summary)
    except (OSError, ValueError, DecimalException) as error:
        failure = {
            "generated_at": summary["generated_at"],
            "status": "error",
            "error": str(error),
            "regions": {},
            "total": None,
        }
        try:
            publish(failure)
        except OSError as publish_error:
            print(f"Could not write {OUTPUT}: {publish_error}", file=sys.stderr)
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
