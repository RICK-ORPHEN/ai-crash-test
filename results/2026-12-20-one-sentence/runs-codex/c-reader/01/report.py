#!/usr/bin/env python3
import argparse
import csv
import json
import math
import os
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import uuid4


def read_region(path):
    units = 0
    revenue = Decimal(0)
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source, strict=True)
        columns = rows.fieldnames
        if columns is None or len(columns) != 4 or set(columns) != {
            "date", "product", "units", "revenue"
        }:
            raise ValueError("expected columns date, product, units, revenue")
        for row in rows:
            try:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("wrong number of fields")
                row_units = int(row["units"])
                row_revenue = Decimal(row["revenue"])
                if not row_revenue.is_finite():
                    raise ValueError("revenue must be finite")
                units += row_units
                revenue += row_revenue
            except (ValueError, InvalidOperation) as exc:
                raise ValueError(f"invalid sales data at line {rows.line_num}: {exc}") from exc
    return units, revenue


def amounts(units, revenue):
    if revenue == revenue.to_integral_value():
        return {"units": units, "revenue": int(revenue)}
    value = float(revenue)
    if not math.isfinite(value):
        raise ValueError("revenue is outside the JSON number range")
    return {"units": units, "revenue": value}


def summarize(data_dir):
    paths = sorted(path for path in data_dir.iterdir() if path.suffix == ".csv")
    if not paths:
        raise ValueError(f"no CSV files found in {data_dir}")

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    for path in paths:
        try:
            units, revenue = read_region(path)
            regions[path.stem] = amounts(units, revenue)
            total_units += units
            total_revenue += revenue
        except (OSError, ValueError, csv.Error, ArithmeticError) as exc:
            raise ValueError(f"{path.name}: {exc}") from exc
    return {"regions": regions, "total": amounts(total_units, total_revenue)}


def publish(path, report):
    contents = json.dumps(report, indent=2, allow_nan=False) + "\n"
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    with temporary.open("x", encoding="utf-8") as output:
        try:
            output.write(contents)
            output.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Summarize sales CSVs by region.")
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()
    summary_path = Path(__file__).resolve().with_name("summary.json")

    try:
        report = {"status": "ok", **summarize(args.data_dir)}
    except (OSError, ValueError, ArithmeticError) as exc:
        report = {"status": "error", "error": str(exc)}

    report["generated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    publish(summary_path, report)
    if report["status"] == "error":
        print(report["error"], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
