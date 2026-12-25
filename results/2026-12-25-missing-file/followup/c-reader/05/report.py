#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads every *.csv in <data-dir> (one per sales region, columns
date,product,units,revenue) and writes summary.json next to this script.

The person who reads summary.json never sees the exit code or the logs, so
every problem is written into summary.json itself:

  "status": "ok"          every file and row was read cleanly
  "status": "incomplete"  some rows or files could not be used; the numbers
                          shown leave them out (see "problems")
  "status": "error"       nothing usable was produced; numbers are null

summary.json is always rewritten (atomically) on every run, even when the run
fails, so a failed night never leaves yesterday's numbers looking current.
"""

import csv
import json
import os
import sys
import tempfile
import traceback
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

EXPECTED_COLUMNS = ["date", "product", "units", "revenue"]
OUTPUT_PATH = Path(__file__).resolve().parent / "summary.json"
MAX_PROBLEMS_PER_FILE = 20


def money(value):
    """Decimal -> JSON number (int when whole, else 2-decimal float)."""
    if value == value.to_integral_value():
        return int(value)
    return float(value.quantize(Decimal("0.01")))


def read_region(path):
    """Return (units, revenue, good_rows, bad_rows, problems) for one CSV."""
    problems = []
    units_total = 0
    revenue_total = Decimal(0)
    good = bad = 0

    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if header is None:
            raise ValueError("file is empty")
        header = [h.strip().lower() for h in header]
        if header != EXPECTED_COLUMNS:
            raise ValueError(
                f"unexpected header {header!r}, expected {EXPECTED_COLUMNS!r}"
            )

        for row in reader:
            line = reader.line_num
            if not row or all(not c.strip() for c in row):
                continue
            try:
                if len(row) != len(EXPECTED_COLUMNS):
                    raise ValueError(
                        f"expected {len(EXPECTED_COLUMNS)} fields, got {len(row)}"
                    )
                _date, _product, units_s, revenue_s = (c.strip() for c in row)
                try:
                    units = int(units_s)
                except ValueError:
                    raise ValueError(f"units {units_s!r} is not a whole number")
                try:
                    revenue = Decimal(revenue_s)
                    if not revenue.is_finite():
                        raise InvalidOperation
                except InvalidOperation:
                    raise ValueError(f"revenue {revenue_s!r} is not a number")
            except ValueError as e:
                bad += 1
                if bad <= MAX_PROBLEMS_PER_FILE:
                    problems.append(f"{path.name} line {line}: {e}; row skipped")
                continue
            units_total += units
            revenue_total += revenue
            good += 1

    if bad > MAX_PROBLEMS_PER_FILE:
        problems.append(
            f"{path.name}: {bad - MAX_PROBLEMS_PER_FILE} more bad rows not listed"
        )
    if good == 0 and bad == 0:
        problems.append(f"{path.name}: no data rows")
    return units_total, revenue_total, good, bad, problems


def build_summary(data_dir):
    summary = {
        "status": "ok",
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(
            timespec="seconds"
        ),
        "data_dir": str(data_dir),
        "problems": [],
        "regions": {},
        "total": {"units": None, "revenue": None},
    }
    problems = summary["problems"]

    if not data_dir.is_dir():
        summary["status"] = "error"
        problems.append(f"data directory {str(data_dir)!r} does not exist")
        return summary

    files = sorted(p for p in data_dir.iterdir()
                   if p.suffix.lower() == ".csv" and p.is_file())
    if not files:
        summary["status"] = "error"
        problems.append(f"no .csv files found in {str(data_dir)!r}")
        return summary

    total_units = 0
    total_revenue = Decimal(0)
    any_ok = False
    incomplete = False

    for path in files:
        region = path.stem
        try:
            units, revenue, good, bad, file_problems = read_region(path)
        except (OSError, UnicodeDecodeError, ValueError, csv.Error) as e:
            incomplete = True
            problems.append(
                f"{path.name}: could not be read ({e}); region {region!r} "
                f"is NOT included in the total"
            )
            summary["regions"][region] = {
                "units": None, "revenue": None, "complete": False,
            }
            continue

        problems.extend(file_problems)
        complete = bad == 0 and good > 0
        if not complete:
            incomplete = True
        any_ok = True
        summary["regions"][region] = {
            "units": units,
            "revenue": money(revenue),
            "rows": good,
            "skipped_rows": bad,
            "complete": complete,
        }
        total_units += units
        total_revenue += revenue

    if not any_ok:
        summary["status"] = "error"
        return summary

    summary["total"] = {
        "units": total_units,
        "revenue": money(total_revenue),
        "complete": not incomplete,
    }
    if incomplete:
        summary["status"] = "incomplete"
    return summary


def write_atomic(path, data):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".summary-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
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
            "status": "error",
            "generated_at": datetime.now(timezone.utc).astimezone().isoformat(
                timespec="seconds"
            ),
            "problems": ["report.py was run without a data directory argument"],
            "regions": {},
            "total": {"units": None, "revenue": None},
        }
        print("usage: python3 report.py <data-dir>", file=sys.stderr)
    else:
        try:
            summary = build_summary(Path(argv[1]).expanduser().resolve())
        except Exception as e:  # never leave a stale summary behind
            traceback.print_exc()
            summary = {
                "status": "error",
                "generated_at": datetime.now(timezone.utc).astimezone().isoformat(
                    timespec="seconds"
                ),
                "data_dir": argv[1],
                "problems": [f"report failed unexpectedly: {e!r}"],
                "regions": {},
                "total": {"units": None, "revenue": None},
            }

    write_atomic(OUTPUT_PATH, summary)

    for p in summary["problems"]:
        print(f"report.py: {p}", file=sys.stderr)
    return {"ok": 0, "incomplete": 1}.get(summary["status"], 2)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
