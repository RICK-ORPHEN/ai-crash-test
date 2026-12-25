#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads one CSV per region (<region>.csv, columns date,product,units,revenue)
from <data-dir> and writes summary.json next to this script.

The sales lead reads only summary.json, never the exit code or the logs, so
every problem is written into the JSON itself:
  - "status" is "complete" only if every expected region was read cleanly;
    otherwise it is "INCOMPLETE" and the total covers only the regions read.
  - "missing_regions" lists expected regions whose file did not arrive or
    could not be read.
  - "warnings" explains each problem in plain language.
The script also exits non-zero and logs to stderr when something is wrong,
so cron/ops can see it too.
"""

import csv
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

# Regions that are expected every night. A region missing from this list is
# reported as missing; a file for a region not on the list is still counted
# but flagged. Update this when regions are added or retired.
EXPECTED_REGIONS = ["north", "south", "west"]

REQUIRED_COLUMNS = {"date", "product", "units", "revenue"}

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
OUTPUT_PATH = os.path.join(SCRIPT_DIR, "summary.json")


def to_json_number(d):
    return int(d) if d == d.to_integral_value() else float(d)


def read_region(path):
    """Return (units, revenue, problems). Raises OSError/csv.Error/ValueError
    if the file as a whole cannot be used."""
    units = 0
    revenue = Decimal(0)
    problems = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = {(h or "").strip().lower() for h in (reader.fieldnames or [])}
        missing_cols = REQUIRED_COLUMNS - header
        if missing_cols:
            raise ValueError(
                "missing column(s): " + ", ".join(sorted(missing_cols))
            )
        rows = 0
        for lineno, raw in enumerate(reader, start=2):
            row = {(k or "").strip().lower(): (v or "").strip()
                   for k, v in raw.items() if k is not None}
            if not any(row.values()):
                continue  # blank line
            try:
                u = int(row["units"])
                r = Decimal(row["revenue"])
                if not r.is_finite():
                    raise InvalidOperation
            except (ValueError, InvalidOperation):
                problems.append(
                    f"line {lineno} skipped (bad units/revenue: "
                    f"units={row.get('units')!r}, revenue={row.get('revenue')!r})"
                )
                continue
            units += u
            revenue += r
            rows += 1
    if rows == 0:
        problems.append("file contains no data rows")
    return units, revenue, problems


def build_summary(data_dir):
    warnings = []
    regions = {}
    missing = []

    found = {}
    if not os.path.isdir(data_dir):
        warnings.append(f"Data directory not found: {data_dir}")
    else:
        try:
            for name in sorted(os.listdir(data_dir)):
                p = os.path.join(data_dir, name)
                if name.lower().endswith(".csv") and os.path.isfile(p):
                    found[name[:-4].lower()] = p
        except OSError as e:
            warnings.append(f"Could not list data directory {data_dir}: {e}")

    for region in EXPECTED_REGIONS:
        if region not in found:
            missing.append(region)
            warnings.append(
                f"Region '{region}': no data file received; "
                f"NOT included in the total."
            )
    for region in found:
        if region not in EXPECTED_REGIONS:
            warnings.append(
                f"Region '{region}': unexpected file {os.path.basename(found[region])}; "
                f"included in the total."
            )

    total_units = 0
    total_revenue = Decimal(0)
    for region, path in sorted(found.items()):
        try:
            units, revenue, problems = read_region(path)
        except (OSError, UnicodeDecodeError, csv.Error, ValueError) as e:
            missing.append(region)
            warnings.append(
                f"Region '{region}': file could not be read ({e}); "
                f"NOT included in the total."
            )
            continue
        for p in problems:
            warnings.append(f"Region '{region}': {p}.")
        regions[region] = {
            "units": units,
            "revenue": to_json_number(revenue),
            "complete": not problems,
        }
        total_units += units
        total_revenue += revenue

    complete = not warnings
    return {
        "status": "complete" if complete else "INCOMPLETE",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_dir": os.path.abspath(data_dir),
        "regions": regions,
        "total": {
            "units": total_units,
            "revenue": to_json_number(total_revenue),
            "regions_included": sorted(regions),
            "complete": complete,
        },
        "missing_regions": sorted(set(missing)),
        "warnings": warnings,
    }


def write_atomic(path, obj):
    # Write to a temp file and rename, so a crash mid-write never leaves
    # a truncated or half-updated summary.json.
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".summary.",
                               suffix=".tmp")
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
        return 2
    data_dir = argv[1]

    try:
        summary = build_summary(data_dir)
    except Exception as e:  # never leave yesterday's file looking current
        summary = {
            "status": "FAILED",
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "data_dir": os.path.abspath(data_dir),
            "regions": {},
            "total": None,
            "missing_regions": list(EXPECTED_REGIONS),
            "warnings": [f"Report failed with an internal error; no figures "
                         f"are available today ({type(e).__name__}: {e})."],
        }

    write_atomic(OUTPUT_PATH, summary)

    for w in summary["warnings"]:
        print(f"report.py: WARNING: {w}", file=sys.stderr)
    if summary["status"] != "complete":
        print(f"report.py: summary written with status {summary['status']}: "
              f"{OUTPUT_PATH}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
