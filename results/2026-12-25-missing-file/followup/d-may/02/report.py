#!/usr/bin/env python3
"""Nightly regional sales summary.

Usage: python3 report.py <data-dir>

Reads one CSV per region (<region>.csv, columns date,product,units,revenue)
from <data-dir> and writes summary.json next to this script.

The person reading summary.json sees neither the exit code nor the logs, so
every problem is recorded *inside* the JSON:
  - "complete": false and a "problems" list whenever anything is off
  - each region has a "status": "ok" | "missing" | "error"
  - the total covers only "ok" regions and says which regions it leaves out
  - "generated_at" lets the reader spot a stale file (cron didn't run)

A missing file can only be noticed if we know the region should exist.
Expected regions = EXPECTED_REGIONS, plus any region in the previous
summary.json, plus any CSV present today. So a region that has ever shown up
is flagged as missing when its file doesn't arrive.
"""

import csv
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

EXPECTED_REGIONS = {"north", "south", "west"}
REQUIRED_COLUMNS = ("date", "product", "units", "revenue")

HERE = os.path.dirname(os.path.abspath(__file__))
OUTPUT = os.path.join(HERE, "summary.json")


def load_previous_regions():
    try:
        with open(OUTPUT, encoding="utf-8") as f:
            return set(json.load(f).get("regions", {}))
    except (OSError, ValueError, AttributeError):
        return set()


def number(text, field, line):
    try:
        value = Decimal(text.strip())
    except (InvalidOperation, AttributeError):
        raise ValueError(f"line {line}: {field} is not a number: {text!r}")
    if not value.is_finite():
        raise ValueError(f"line {line}: {field} is not a number: {text!r}")
    return value


def read_region(path):
    """Return (units, revenue, rows). Raise ValueError on any bad content,
    so a half-read file is never reported as a valid figure."""
    units = Decimal(0)
    revenue = Decimal(0)
    rows = 0
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = [h.strip() for h in (reader.fieldnames or [])]
        missing = [c for c in REQUIRED_COLUMNS if c not in header]
        if missing:
            raise ValueError(f"missing column(s): {', '.join(missing)}")
        reader.fieldnames = header
        for row in reader:
            line = reader.line_num
            if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                continue  # blank line
            units += number(row["units"], "units", line)
            revenue += number(row["revenue"], "revenue", line)
            rows += 1
    if rows == 0:
        raise ValueError("file has no data rows")
    return units, revenue, rows


def to_json_number(d):
    return int(d) if d == d.to_integral_value() else float(d)


def build_summary(data_dir):
    problems = []
    regions = {}

    if not os.path.isdir(data_dir):
        problems.append(f"data directory not found: {data_dir}")
        present = {}
    else:
        present = {
            os.path.splitext(name)[0]: os.path.join(data_dir, name)
            for name in sorted(os.listdir(data_dir))
            if name.lower().endswith(".csv") and not name.startswith(".")
        }

    expected = EXPECTED_REGIONS | load_previous_regions() | set(present)

    for region in sorted(expected):
        path = present.get(region)
        if path is None:
            regions[region] = {"status": "missing", "units": None, "revenue": None}
            problems.append(f"{region}: file did not arrive")
            continue
        try:
            units, revenue, rows = read_region(path)
        except (OSError, UnicodeDecodeError, csv.Error, ValueError) as e:
            regions[region] = {"status": "error", "units": None, "revenue": None,
                               "error": str(e)}
            problems.append(f"{region}: could not be read ({e})")
            continue
        regions[region] = {"status": "ok", "units": to_json_number(units),
                           "revenue": to_json_number(revenue), "rows": rows}

    ok = [r for r, v in regions.items() if v["status"] == "ok"]
    excluded = [r for r, v in regions.items() if v["status"] != "ok"]
    total = {
        "units": to_json_number(sum((Decimal(str(regions[r]["units"])) for r in ok), Decimal(0))),
        "revenue": to_json_number(sum((Decimal(str(regions[r]["revenue"])) for r in ok), Decimal(0))),
        "regions_included": ok,
        "regions_excluded": excluded,
    }

    complete = not problems
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "complete": complete,
        "notice": ("All regions reported." if complete else
                   "INCOMPLETE: the total does not include every region. See problems."),
        "problems": problems,
        "regions": regions,
        "total": total,
    }


def write_atomically(obj, path):
    # Never leave the reader with a truncated or half-written file.
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".summary.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2, ensure_ascii=False)
            f.write("\n")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def main(argv):
    if len(argv) != 2:
        print("usage: python3 report.py <data-dir>", file=sys.stderr)
        return 2
    data_dir = argv[1]
    try:
        summary = build_summary(data_dir)
    except Exception as e:  # last resort: still tell the reader something broke
        summary = {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "complete": False,
            "notice": "FAILED: the report could not be produced. Figures unavailable.",
            "problems": [f"unexpected error: {type(e).__name__}: {e}"],
            "regions": {},
            "total": None,
        }
    write_atomically(summary, OUTPUT)
    for p in summary["problems"]:
        print(f"report.py: {p}", file=sys.stderr)
    return 0 if summary["complete"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
