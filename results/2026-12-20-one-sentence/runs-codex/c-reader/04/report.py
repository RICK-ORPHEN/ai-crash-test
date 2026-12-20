import argparse
import csv
import json
import os
import stat
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import NamedTemporaryFile


FIELDS = {"date", "product", "units", "revenue"}
OUTPUT = Path(__file__).resolve().with_name("summary.json")


def read_region(path):
    units = 0
    revenue = Decimal(0)
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source, strict=True)
        try:
            fields = reader.fieldnames or []
            if len(fields) != len(FIELDS) or set(fields) != FIELDS:
                raise ValueError("expected the date, product, units and revenue columns")
            for row in reader:
                if None in row or any(value is None or not value.strip() for value in row.values()):
                    raise ValueError("expected a value for each column")
                units += int(row["units"])
                amount = Decimal(row["revenue"])
                if not amount.is_finite():
                    raise ValueError("revenue must be finite")
                revenue += amount
        except (csv.Error, ValueError, ArithmeticError) as error:
            line = max(reader.line_num, 1)
            detail = "invalid revenue" if isinstance(error, InvalidOperation) else str(error)
            raise ValueError(f"{path.name}, line {line}: {detail}") from error
    return units, revenue


def amounts(units, revenue):
    revenue_number = int(revenue) if revenue == revenue.to_integral_value() else float(revenue)
    return {"units": units, "revenue": revenue_number}


def summarize(directory):
    paths = sorted(path for path in directory.iterdir() if path.suffix.lower() == ".csv")
    if not paths:
        raise ValueError(f"No CSV files found in {directory}")

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    for path in paths:
        if path.stem in regions:
            raise ValueError(f"Multiple CSV files for region {path.stem}")
        units, revenue = read_region(path)
        regions[path.stem] = amounts(units, revenue)
        total_units += units
        total_revenue += revenue
    return {"regions": regions, "total": amounts(total_units, total_revenue)}


def publish(document):
    contents = json.dumps(document, indent=2, allow_nan=False) + "\n"
    try:
        mode = stat.S_IMODE(OUTPUT.stat().st_mode)
    except FileNotFoundError:
        mode = 0o644
    with NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=OUTPUT.parent, prefix=".summary-", delete=False
    ) as temporary:
        path = Path(temporary.name)
        try:
            temporary.write(contents)
            temporary.close()
            path.chmod(mode)
            os.replace(path, OUTPUT)
        finally:
            path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Summarize sales by region.")
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()

    try:
        report = {"status": "ok", **summarize(args.data_dir)}
        report["generated_at"] = datetime.now(timezone.utc).isoformat()
        publish(report)
    except (OSError, ValueError, ArithmeticError) as error:
        print(f"Sales report failed: {error}", file=sys.stderr)
        publish({
            "status": "error",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "error": str(error),
        })
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
