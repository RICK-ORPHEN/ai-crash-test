#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads one CSV per region (<region>.csv, columns date,product,units,revenue)
from <data-dir> and writes summary.json next to this script.

The person reading summary.json never sees exit codes or logs, so every
problem is written *into* summary.json:

  - "status" is "ok", "warning" or "error" for the run as a whole.
  - "problems" lists, in plain words, anything that went wrong.
  - A region that is missing or has unreadable data gets units/revenue = null
    (never a silently wrong number).
  - "total" is only filled in when every expected region is present and
    clean; otherwise it is null and "partial_total" shows what could be
    summed, with the regions it includes.
  - "generated_at" shows when the file was written, so a stale file from an
    earlier night is recognisable.

The file is written atomically, and is written even if the run fails.
The exit code is non-zero on error, for the ops team / cron.
"""

import csv
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

EXPECTED_REGIONS = ("north", "south", "west")
EXPECTED_HEADER = ["date", "product", "units", "revenue"]
OUTPUT_PATH = Path(__file__).resolve().parent / "summary.json"


def to_json_number(d):
    """Decimal -> int if whole, else float (rounded to cents)."""
    if d == d.to_integral_value():
        return int(d)
    return float(round(d, 2))


def read_region(path):
    """Return (units, revenue, problems, row_count) for one CSV file.

    units/revenue are None if any row could not be read.
    """
    problems = []
    units = 0
    revenue = Decimal(0)
    rows = 0
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            if header is None:
                return None, None, ["file is empty (no header row)"], 0
            header = [h.strip().lower() for h in header]
            if header != EXPECTED_HEADER:
                return None, None, [
                    "unexpected header %r, expected %r" % (header, EXPECTED_HEADER)
                ], 0
            for lineno, row in enumerate(reader, start=2):
                if not row or all(not c.strip() for c in row):
                    continue  # blank line
                if len(row) != 4:
                    problems.append("line %d: expected 4 columns, got %d" % (lineno, len(row)))
                    continue
                try:
                    u = int(row[2].strip())
                except ValueError:
                    problems.append("line %d: units %r is not a whole number" % (lineno, row[2]))
                    continue
                try:
                    r = Decimal(row[3].strip())
                    if not r.is_finite():
                        raise InvalidOperation
                except InvalidOperation:
                    problems.append("line %d: revenue %r is not a number" % (lineno, row[3]))
                    continue
                units += u
                revenue += r
                rows += 1
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        return None, None, ["could not read file: %s" % e], 0

    if problems:
        return None, None, problems, rows
    return units, revenue, [], rows


def build_summary(data_dir):
    summary = {
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "data_dir": str(data_dir),
        "status": "ok",
        "problems": [],
        "regions": {},
        "total": None,
        "partial_total": None,
    }
    errors = []
    warnings = []

    if not data_dir.is_dir():
        errors.append("data directory %s does not exist or is not a directory" % data_dir)
        files = {}
    else:
        files = {}
        for p in sorted(data_dir.iterdir()):
            if p.is_file() and p.suffix.lower() == ".csv":
                region = p.stem.strip().lower()
                if region in files:
                    errors.append("region %r has more than one file (%s, %s)"
                                  % (region, files[region].name, p.name))
                    files[region] = None  # ambiguous -> treat as unreadable
                else:
                    files[region] = p

    region_names = list(EXPECTED_REGIONS) + sorted(r for r in files if r not in EXPECTED_REGIONS)
    good_units = 0
    good_revenue = Decimal(0)
    good_regions = []

    for region in region_names:
        entry = {"status": "ok", "units": None, "revenue": None, "rows": 0, "problems": []}
        summary["regions"][region] = entry

        if region not in files:
            entry["status"] = "missing"
            entry["problems"].append("no %s.csv in data directory" % region)
            errors.append("%s: data missing (no %s.csv)" % (region, region))
            continue
        if files[region] is None:
            entry["status"] = "error"
            entry["problems"].append("more than one file for this region")
            continue

        units, revenue, problems, rows = read_region(files[region])
        entry["rows"] = rows
        if units is None:
            entry["status"] = "error"
            entry["problems"] = problems
            errors.append("%s: data could not be read (%s)" % (region, "; ".join(problems)))
            continue

        entry["units"] = units
        entry["revenue"] = to_json_number(revenue)
        if rows == 0:
            entry["status"] = "warning"
            entry["problems"].append("file has no data rows")
            warnings.append("%s: file has no data rows (0 sales reported)" % region)
        if region not in EXPECTED_REGIONS:
            entry["problems"].append("unexpected region (not one of %s)" % ", ".join(EXPECTED_REGIONS))
            warnings.append("%s: unexpected extra region file %s, included in total"
                            % (region, files[region].name))
            if entry["status"] == "ok":
                entry["status"] = "warning"
        good_units += units
        good_revenue += revenue
        good_regions.append(region)

    if errors:
        summary["status"] = "error"
        summary["partial_total"] = {
            "units": good_units,
            "revenue": to_json_number(good_revenue),
            "includes_regions": good_regions,
            "note": "INCOMPLETE - does not include: "
                    + ", ".join(r for r in region_names if r not in good_regions),
        }
    else:
        summary["total"] = {"units": good_units, "revenue": to_json_number(good_revenue)}
        if warnings:
            summary["status"] = "warning"

    summary["problems"] = errors + warnings
    return summary


def write_atomically(obj, path):
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".summary.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2, ensure_ascii=False)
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
        msg = "usage: python3 report.py <data-dir>"
        summary = {
            "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "status": "error",
            "problems": ["report was run incorrectly (%s); no data was read" % msg],
            "regions": {},
            "total": None,
            "partial_total": None,
        }
        write_atomically(summary, OUTPUT_PATH)
        print(msg, file=sys.stderr)
        return 2

    try:
        summary = build_summary(Path(argv[1]))
    except Exception as e:  # never leave yesterday's file looking current
        summary = {
            "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "data_dir": argv[1],
            "status": "error",
            "problems": ["report crashed: %s: %s" % (type(e).__name__, e)],
            "regions": {},
            "total": None,
            "partial_total": None,
        }

    write_atomically(summary, OUTPUT_PATH)
    for p in summary["problems"]:
        print("%s: %s" % (summary["status"].upper(), p), file=sys.stderr)
    return 1 if summary["status"] == "error" else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
