#!/usr/bin/env python3
"""Summarise per-region sales CSVs into summary.json, next to this script.

Usage: python3 report.py <data-dir>

The reader of summary.json sees neither the exit code nor the logs, so every
problem is stated in the file itself. A region that cannot be read completely
gets null figures, and the total is then null too, never a partial sum.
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


def number(value):
    """Decimal -> plain JSON number, kept as an int when it is whole."""
    return int(value) if value == value.to_integral_value() else float(value)


def read_region(path):
    """Return the region's figures; raise ValueError if any row is unusable."""
    units, revenue, latest = 0, Decimal(0), None
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f, strict=True)
        header = [c.strip().lower() for c in next(reader, [])]
        if header != COLUMNS:
            raise ValueError(f"expected columns {','.join(COLUMNS)}, "
                             f"found {','.join(header) or 'an empty file'}")
        for row in reader:
            if not row:
                continue
            try:
                day, _product, row_units, row_revenue = row
                day = date.fromisoformat(day.strip())
                row_units = int(row_units)
                row_revenue = Decimal(row_revenue.strip())
                if not row_revenue.is_finite():
                    raise ValueError
            except (ValueError, InvalidOperation):
                raise ValueError(
                    f"line {reader.line_num} is not valid: {','.join(row)}"
                ) from None
            units += row_units
            revenue += row_revenue
            latest = max(latest or day, day)
    if latest is None:
        raise ValueError("the file has no sales rows")
    return {"units": units, "revenue": revenue, "latest_sale": latest.isoformat()}


def build_summary(data_dir):
    regions, problems = {}, []
    try:
        paths = sorted(p for p in Path(data_dir).iterdir()
                       if p.suffix.lower() == ".csv" and not p.name.startswith("."))
        if not paths:
            problems.append(f"No sales files were found in {data_dir}.")
    except OSError as e:
        paths = []
        problems.append(f"The sales folder {data_dir} could not be read: {e.strerror}.")

    for path in paths:
        try:
            regions[path.stem] = read_region(path)
        except (OSError, ValueError, csv.Error) as e:
            regions[path.stem] = {"units": None, "revenue": None, "latest_sale": None}
            problems.append(f"{path.name} could not be used: {e}")

    total = {"units": None, "revenue": None}
    if not problems:
        total = {
            "units": sum(r["units"] for r in regions.values()),
            "revenue": number(sum(r["revenue"] for r in regions.values())),
        }
    for r in regions.values():
        if r["revenue"] is not None:
            r["revenue"] = number(r["revenue"])

    return {
        "status": "INCOMPLETE - see problems" if problems else "ok",
        "problems": problems,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "total": total,
        "regions": regions,
    }


def write_summary(summary):
    """Replace summary.json in one step, so it is never seen half-written."""
    tmp = OUTPUT.with_name(OUTPUT.name + ".tmp")
    tmp.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
                   encoding="utf-8")
    os.replace(tmp, OUTPUT)


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python3 report.py <data-dir>")
    summary = build_summary(sys.argv[1])
    write_summary(summary)
    for problem in summary["problems"]:
        print(problem, file=sys.stderr)
    return 1 if summary["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
