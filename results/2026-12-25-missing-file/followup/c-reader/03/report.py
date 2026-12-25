#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads every *.csv in <data-dir> (one file per region, columns
date,product,units,revenue) and writes summary.json next to this script.

The person reading summary.json never sees the exit code or the logs, so
every problem is written INTO summary.json:

  "status": "ok"         - every file and row was read; numbers are complete
  "status": "incomplete" - some rows/files were skipped; numbers are too low,
                           see "problems"
  "status": "failed"     - nothing usable could be read; there are no numbers,
                           see "problems"

summary.json is always rewritten (atomically), even on failure, so a stale
file from an earlier night can never pass for today's report. "generated_at"
shows when it was produced. The exit code is non-zero unless status is "ok",
and problems are also printed to stderr, for the ops team / cron.
"""

import csv
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

REQUIRED_COLUMNS = ("date", "product", "units", "revenue")
OUTPUT_PATH = Path(__file__).resolve().parent / "summary.json"


def to_json_number(value):
    """Decimal -> int when whole, else float (for JSON output)."""
    return int(value) if value == value.to_integral_value() else float(value)


def read_region(path, problems):
    """Return (units, revenue, rows_read, rows_skipped) or None if unreadable."""
    try:
        with open(path, newline="", encoding="utf-8-sig") as fh:
            reader = csv.DictReader(fh)
            header = [h.strip().lower() for h in (reader.fieldnames or [])]
            missing = [c for c in REQUIRED_COLUMNS if c not in header]
            if missing:
                problems.append(
                    f"{path.name}: file skipped, missing column(s) "
                    f"{', '.join(missing)} (header was: {reader.fieldnames})"
                )
                return None
            reader.fieldnames = header

            units_total = 0
            revenue_total = Decimal(0)
            rows_read = rows_skipped = 0
            for row in reader:
                line = reader.line_num
                if all((v or "").strip() == "" for k, v in row.items() if k is not None):
                    continue  # blank line
                try:
                    units = int((row["units"] or "").strip())
                    revenue = Decimal((row["revenue"] or "").strip())
                    if not revenue.is_finite():
                        raise InvalidOperation
                except (ValueError, InvalidOperation):
                    rows_skipped += 1
                    problems.append(
                        f"{path.name} line {line}: row skipped, bad units/revenue "
                        f"(units={row.get('units')!r}, revenue={row.get('revenue')!r})"
                    )
                    continue
                units_total += units
                revenue_total += revenue
                rows_read += 1
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        problems.append(f"{path.name}: file skipped, could not be read ({exc})")
        return None

    if rows_read == 0 and rows_skipped == 0:
        problems.append(f"{path.name}: file has no data rows")
    return units_total, revenue_total, rows_read, rows_skipped


def build_summary(data_dir):
    problems = []
    regions = {}
    total_units = 0
    total_revenue = Decimal(0)

    if not data_dir.is_dir():
        problems.append(f"data directory not found: {data_dir}")
        files = []
    else:
        files = sorted(p for p in data_dir.iterdir()
                       if p.suffix.lower() == ".csv" and p.is_file())
        if not files:
            problems.append(f"no .csv files found in {data_dir}")

    for path in files:
        result = read_region(path, problems)
        if result is None:
            continue
        units, revenue, rows_read, rows_skipped = result
        regions[path.stem] = {
            "units": units,
            "revenue": to_json_number(revenue),
            "rows_read": rows_read,
            "rows_skipped": rows_skipped,
        }
        total_units += units
        total_revenue += revenue

    if not regions:
        status = "failed"
    elif problems:
        status = "incomplete"
    else:
        status = "ok"

    summary = {
        "status": status,
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "data_dir": str(data_dir),
        "problems": problems,
    }
    if status == "failed":
        summary["regions"] = {}
        summary["total"] = None
    else:
        summary["regions"] = regions
        summary["total"] = {
            "units": total_units,
            "revenue": to_json_number(total_revenue),
        }
    return summary


def write_atomically(path, data):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".summary-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def main(argv):
    if len(argv) != 2:
        summary = {
            "status": "failed",
            "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "data_dir": None,
            "problems": ["report.py was run without a data directory argument"],
            "regions": {},
            "total": None,
        }
    else:
        try:
            summary = build_summary(Path(argv[1]))
        except Exception as exc:  # never leave yesterday's file looking current
            summary = {
                "status": "failed",
                "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
                "data_dir": argv[1],
                "problems": [f"unexpected error: {type(exc).__name__}: {exc}"],
                "regions": {},
                "total": None,
            }

    write_atomically(OUTPUT_PATH, summary)

    for p in summary["problems"]:
        print(f"report.py: {p}", file=sys.stderr)
    if summary["status"] != "ok":
        print(f"report.py: status={summary['status']}, wrote {OUTPUT_PATH}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
