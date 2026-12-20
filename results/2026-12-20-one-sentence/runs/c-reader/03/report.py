#!/usr/bin/env python3
"""Summarise per-region sales CSVs into summary.json, next to this script.

Usage: python3 report.py <data-dir>

The reader of summary.json sees neither the exit code nor the logs, so every
problem is stated in the file itself. A region that can't be read in full gets
null figures plus an "error", and the total is null rather than a partial sum.
"""
import csv
import json
import os
import sys
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

COLUMNS = ["date", "product", "units", "revenue"]
OUTPUT = Path(__file__).resolve().parent / "summary.json"


def to_revenue(text):
    value = Decimal(text)
    if not value.is_finite():
        raise ValueError(f"invalid revenue {text!r}")
    return value


def read_region(path):
    units, revenue, latest = 0, Decimal(0), None
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f, strict=True)
        header = [name.strip() for name in next(reader, [])]
        if header != COLUMNS:
            raise ValueError(f"expected columns {','.join(COLUMNS)}; found {','.join(header) or 'nothing'}")
        for row in reader:
            if not row:
                continue
            if len(row) != len(COLUMNS):
                raise ValueError(f"line {reader.line_num}: expected {len(COLUMNS)} values, found {len(row)}")
            try:
                day = date.fromisoformat(row[0].strip())
                units += int(row[2])
                revenue += to_revenue(row[3].strip())
            except (ValueError, InvalidOperation):
                raise ValueError(f"line {reader.line_num}: invalid date, units or revenue: {','.join(row)}") from None
            latest = max(latest or day, day)
    if latest is None:
        raise ValueError("file has no sales rows")
    return units, revenue, latest


def number(value):
    """Decimal -> JSON number, without a trailing .0 on whole amounts."""
    return int(value) if value == value.to_integral_value() else float(value)


def build_summary(data_dir):
    regions, problems = {}, []
    total_units, total_revenue = 0, Decimal(0)
    try:
        paths = sorted(
            p for p in Path(data_dir).iterdir()
            if p.suffix.lower() == ".csv" and not p.name.startswith(".")
        )
        if not paths:
            problems.append("No sales CSV files were found.")
    except OSError as e:
        paths = []
        problems.append(f"The sales data folder could not be read: {e}")

    for path in paths:
        try:
            units, revenue, latest = read_region(path)
        except (OSError, ValueError, csv.Error) as e:
            regions[path.stem] = {"units": None, "revenue": None, "error": str(e)}
            problems.append(f"{path.name}: {e}")
            continue
        regions[path.stem] = {
            "units": units,
            "revenue": number(revenue),
            "latest_sale": latest.isoformat(),
        }
        total_units += units
        total_revenue += revenue

    summary = {
        "status": "INCOMPLETE - no total, see problems" if problems else "ok",
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    if problems:
        summary["problems"] = problems
    summary["regions"] = regions
    summary["total"] = {
        "units": None if problems else total_units,
        "revenue": None if problems else number(total_revenue),
    }
    return summary


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python3 report.py <data-dir>")
    summary = build_summary(sys.argv[1])

    # Replace in one step so the reader never opens a half-written file.
    tmp = OUTPUT.with_name(OUTPUT.name + ".tmp")
    tmp.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, OUTPUT)

    for problem in summary.get("problems", []):
        print(problem, file=sys.stderr)
    return 1 if "problems" in summary else 0


if __name__ == "__main__":
    sys.exit(main())
