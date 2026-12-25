#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads one CSV per region (<region>.csv, columns date,product,units,revenue)
from <data-dir> and writes summary.json next to this script.

The person reading summary.json sees neither the exit code nor the logs, so
every problem (missing region, unreadable file, bad rows) is recorded *inside*
summary.json: "status" is "ok" only when all expected regions were read
cleanly; otherwise it is "incomplete" and "problems" explains why. The exit
code is also non-zero in that case so cron/ops can notice too.
"""

import csv
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

EXPECTED_REGIONS = ("north", "south", "west")
REQUIRED_COLUMNS = ("date", "product", "units", "revenue")
OUTPUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "summary.json")


def to_json_number(d):
    return int(d) if d == d.to_integral_value() else float(d)


def read_region(path):
    """Return (units, revenue, problems) for one region CSV."""
    units = 0
    revenue = Decimal(0)
    problems = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = [h.strip() for h in (reader.fieldnames or [])]
        missing = [c for c in REQUIRED_COLUMNS if c not in header]
        if missing:
            raise ValueError(f"missing column(s): {', '.join(missing)}")
        reader.fieldnames = header
        rows = 0
        for row in reader:
            if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                continue  # blank line
            line = reader.line_num
            try:
                u = int(row["units"].strip())
                r = Decimal(row["revenue"].strip())
                if not r.is_finite():
                    raise InvalidOperation
            except (AttributeError, ValueError, InvalidOperation):
                problems.append(
                    f"line {line}: bad units/revenue "
                    f"(units={row.get('units')!r}, revenue={row.get('revenue')!r}); row skipped"
                )
                continue
            units += u
            revenue += r
            rows += 1
        if rows == 0 and not problems:
            problems.append("file has no data rows")
    return units, revenue, problems


def build_summary(data_dir):
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_dir": os.path.abspath(data_dir),
        "status": "ok",
        "problems": [],
        "regions": {},
        "total": {"units": 0, "revenue": 0},
    }
    problems = summary["problems"]

    try:
        csv_files = sorted(
            n for n in os.listdir(data_dir)
            if n.lower().endswith(".csv") and os.path.isfile(os.path.join(data_dir, n))
        )
    except OSError as e:
        problems.append(f"cannot read data directory: {e}")
        csv_files = []

    found = {os.path.splitext(n)[0].lower(): n for n in csv_files}

    for region in EXPECTED_REGIONS:
        if region not in found:
            problems.append(f"{region}: no {region}.csv found; region NOT included in total")
    for region in found:
        if region not in EXPECTED_REGIONS:
            problems.append(f"{region}: unexpected region file {found[region]!r}; included in total")

    total_units = 0
    total_revenue = Decimal(0)
    for region in sorted(found):
        path = os.path.join(data_dir, found[region])
        try:
            units, revenue, region_problems = read_region(path)
        except (OSError, UnicodeDecodeError, csv.Error, ValueError) as e:
            problems.append(f"{region}: could not read {found[region]!r} ({e}); region NOT included in total")
            summary["regions"][region] = {"units": None, "revenue": None, "error": str(e)}
            continue
        entry = {"units": units, "revenue": to_json_number(revenue)}
        if region_problems:
            entry["problems"] = region_problems
            problems.extend(f"{region}: {p}" for p in region_problems)
        summary["regions"][region] = entry
        total_units += units
        total_revenue += revenue

    summary["total"] = {"units": total_units, "revenue": to_json_number(total_revenue)}
    if problems:
        summary["status"] = "incomplete"
    return summary


def write_atomically(obj, path):
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".summary.", suffix=".json.tmp")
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
        print("usage: python3 report.py <data-dir>", file=sys.stderr)
        summary = {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "status": "incomplete",
            "problems": ["report.py was run without a data directory; no data read"],
            "regions": {},
            "total": {"units": None, "revenue": None},
        }
    else:
        try:
            summary = build_summary(argv[1])
        except Exception as e:  # never leave yesterday's file looking current
            summary = {
                "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "status": "incomplete",
                "problems": [f"report failed unexpectedly: {type(e).__name__}: {e}"],
                "regions": {},
                "total": {"units": None, "revenue": None},
            }

    write_atomically(summary, OUTPUT_PATH)
    for p in summary["problems"]:
        print(f"WARNING: {p}", file=sys.stderr)
    return 0 if summary["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
