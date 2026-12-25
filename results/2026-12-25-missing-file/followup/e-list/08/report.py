#!/usr/bin/env python3
"""Summarise per-region sales CSVs into summary.json.

Usage: python3 report.py <data-dir>

Each <region>.csv in <data-dir> has the header: date,product,units,revenue
summary.json is written next to this script.

The person reading summary.json never sees the exit code or logs, so every
problem (missing region, unreadable file, bad rows, crash) is recorded inside
summary.json itself via "status" and "problems". A previous night's file is
always replaced, so a stale summary can't pass for a fresh one.
"""

import csv
import json
import os
import sys
import tempfile
import traceback
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

EXPECTED_REGIONS = ("north", "south", "west")
EXPECTED_HEADER = ["date", "product", "units", "revenue"]
OUTPUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "summary.json")


def num(d):
    """Decimal -> int when whole, else float, for JSON."""
    return int(d) if d == d.to_integral_value() else float(d)


def read_region(path):
    """Return (units, revenue, rows, problems) for one CSV."""
    problems = []
    units = 0
    revenue = Decimal(0)
    rows = 0
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if header is None:
            return None, None, 0, ["file is empty (no header)"]
        if [h.strip().lower() for h in header] != EXPECTED_HEADER:
            return None, None, 0, [
                "unexpected header %r (expected %s)" % (header, ",".join(EXPECTED_HEADER))
            ]
        for lineno, row in enumerate(reader, start=2):
            if not row or all(not c.strip() for c in row):
                continue
            if len(row) != 4:
                problems.append("line %d skipped: expected 4 fields, got %d" % (lineno, len(row)))
                continue
            try:
                u = int(row[2].strip())
                r = Decimal(row[3].strip())
                if not r.is_finite():
                    raise InvalidOperation
            except (ValueError, InvalidOperation):
                problems.append("line %d skipped: bad units/revenue %r" % (lineno, row[2:4]))
                continue
            units += u
            revenue += r
            rows += 1
    if rows == 0:
        problems.append("no data rows")
    return units, revenue, rows, problems


def build_summary(data_dir):
    problems = []
    regions = {}

    if not os.path.isdir(data_dir):
        raise FileNotFoundError("data directory not found: %s" % data_dir)

    found = {
        name[:-4]: os.path.join(data_dir, name)
        for name in sorted(os.listdir(data_dir))
        if name.lower().endswith(".csv") and os.path.isfile(os.path.join(data_dir, name))
    }

    for region in EXPECTED_REGIONS:
        if region not in found:
            regions[region] = {"status": "missing", "units": None, "revenue": None, "rows": 0}
            problems.append("%s: no %s.csv in data directory - region NOT included in total" % (region, region))

    for region, path in found.items():
        if region not in EXPECTED_REGIONS:
            problems.append("%s: unexpected file %s.csv (included in total)" % (region, region))
        try:
            units, revenue, rows, file_problems = read_region(path)
        except (OSError, UnicodeDecodeError, csv.Error) as e:
            units, revenue, rows, file_problems = None, None, 0, ["could not read file: %s" % e]
        if units is None:
            regions[region] = {"status": "error", "units": None, "revenue": None, "rows": 0}
            problems.extend("%s: %s - region NOT included in total" % (region, p) for p in file_problems)
        else:
            regions[region] = {
                "status": "ok" if not file_problems else "partial",
                "units": units,
                "revenue": num(revenue),
                "rows": rows,
            }
            problems.extend("%s: %s" % (region, p) for p in file_problems)

    included = [r for r, v in regions.items() if v["units"] is not None]
    total_units = sum(regions[r]["units"] for r in included)
    total_revenue = sum((Decimal(str(regions[r]["revenue"])) for r in included), Decimal(0))
    complete = not problems

    return {
        "status": "ok" if complete else "incomplete",
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "data_dir": os.path.abspath(data_dir),
        "problems": problems,
        "regions": {r: regions[r] for r in sorted(regions)},
        "total": {
            "units": total_units,
            "revenue": num(total_revenue),
            "complete": complete,
            "regions_included": sorted(included),
        },
    }


def write_atomic(obj, path):
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(prefix=".summary.", suffix=".tmp", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2)
            f.write("\n")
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
        msg = "usage: python3 report.py <data-dir>"
        summary = {"status": "error", "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
                   "problems": ["report.py was run without a data directory - no figures produced"],
                   "regions": {}, "total": None}
        write_atomic(summary, OUTPUT_PATH)
        print(msg, file=sys.stderr)
        return 2

    try:
        summary = build_summary(argv[1])
    except Exception as e:
        traceback.print_exc()
        summary = {
            "status": "error",
            "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "data_dir": os.path.abspath(argv[1]),
            "problems": ["report failed - no figures produced: %s: %s" % (type(e).__name__, e)],
            "regions": {},
            "total": None,
        }
        write_atomic(summary, OUTPUT_PATH)
        return 1

    write_atomic(summary, OUTPUT_PATH)
    for p in summary["problems"]:
        print("WARNING: " + p, file=sys.stderr)
    return 0 if summary["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
