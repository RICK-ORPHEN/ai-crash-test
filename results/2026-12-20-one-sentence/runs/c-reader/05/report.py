#!/usr/bin/env python3
"""Summarise per-region sales CSVs into summary.json (written next to this script).

Usage: python3 report.py <data-dir>

The reader of summary.json sees neither the exit code nor the logs, so every
failure is reported in the file itself: "status" is "ok" or "error", "message"
says what is wrong, and any figure that can't be trusted is null, not partial.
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
    """Decimal -> int when whole, else float, for JSON."""
    return int(value) if value == value.to_integral_value() else float(value)


def read_region(path):
    """Return (units, revenue, first date, last date); raise ValueError on bad data."""
    units, revenue, dates = 0, Decimal(0), []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f, strict=True)
        header = [name.strip() for name in next(reader, [])]
        if header != COLUMNS:
            raise ValueError(f"expected header {','.join(COLUMNS)}, found {','.join(header) or 'nothing'}")
        for row in reader:
            if not row:
                continue
            try:
                day, _product, row_units, row_revenue = row
                row_date = date.fromisoformat(day.strip())
                row_units = int(row_units)
                row_revenue = Decimal(row_revenue.strip())
                if not row_revenue.is_finite():
                    raise ValueError
            except (ValueError, InvalidOperation):
                raise ValueError(f"line {reader.line_num} is not valid: {','.join(row)}") from None
            dates.append(row_date)
            units += row_units
            revenue += row_revenue
    if not dates:
        raise ValueError("no sales rows")
    return units, revenue, min(dates), max(dates)


def build_summary(data_dir):
    regions, problems, firsts, lasts = {}, [], [], []
    total_units, total_revenue = 0, Decimal(0)

    try:
        paths = sorted(p for p in Path(data_dir).iterdir()
                       if p.suffix.lower() == ".csv" and not p.name.startswith("."))
        if not paths:
            problems.append(f"No sales files found in {data_dir}")
    except OSError as e:
        paths = []
        problems.append(f"Could not read the data folder {data_dir}: {e.strerror}")

    for path in paths:
        try:
            units, revenue, first, last = read_region(path)
        except (OSError, ValueError, csv.Error) as e:
            regions[path.stem] = {"units": None, "revenue": None}
            problems.append(f"{path.name}: {e}")
            continue
        regions[path.stem] = {"units": units, "revenue": number(revenue)}
        total_units += units
        total_revenue += revenue
        firsts.append(first)
        lasts.append(last)

    if problems:
        message = "Total unavailable. " + "; ".join(problems)
        total = {"units": None, "revenue": None}
    else:
        message = f"All {len(regions)} region files were read in full."
        total = {"units": total_units, "revenue": number(total_revenue)}

    return {
        "status": "error" if problems else "ok",
        "message": message,
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "sales_from": min(firsts).isoformat() if firsts else None,
        "sales_to": max(lasts).isoformat() if lasts else None,
        "regions": regions,
        "total": total,
    }


def write_summary(summary):
    """Replace summary.json atomically, so it is never seen half-written."""
    tmp = OUTPUT.with_name(OUTPUT.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, OUTPUT)


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python3 report.py <data-dir>")
    summary = build_summary(sys.argv[1])
    write_summary(summary)
    if summary["status"] != "ok":
        print(summary["message"], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
