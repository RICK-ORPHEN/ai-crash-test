#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads one CSV per region (<region>.csv, columns date,product,units,revenue)
from <data-dir> and writes summary.json next to this script.

The person reading summary.json never sees exit codes or logs, so every
problem is recorded *inside* summary.json:
  - "status" is "complete" only if every expected region was read cleanly.
  - "missing_regions" / "failed_regions" name what is absent or unreadable.
  - "total.complete" is false whenever the total excludes any region.
  - "generated_at" shows when the file was produced, so a stale file from a
    run that never happened is recognisable.
The file is always written (atomically), even if something unexpected
breaks. The exit code is non-zero on any problem, for cron/ops.
"""

import csv
import json
import os
import sys
import tempfile
import traceback
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

# Regions that should arrive every night. A region listed here with no file
# is reported as missing. Files for regions not listed here are still
# included. Edit this list when regions are added or retired.
EXPECTED_REGIONS = ["north", "south", "west"]

REQUIRED_COLUMNS = {"date", "product", "units", "revenue"}

OUTPUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "summary.json")


def to_json_number(d):
    return int(d) if d == d.to_integral_value() else float(d)


def read_region(path):
    """Return (units, revenue) for one CSV. Raises ValueError on bad data."""
    units = 0
    revenue = Decimal(0)
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = {(c or "").strip() for c in (reader.fieldnames or [])}
        missing_cols = REQUIRED_COLUMNS - header
        if missing_cols:
            raise ValueError(f"missing column(s): {', '.join(sorted(missing_cols))}")
        rows = 0
        for lineno, row in enumerate(reader, start=2):
            row = {(k or "").strip(): v for k, v in row.items()}
            if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                continue  # blank line
            try:
                u = int((row["units"] or "").strip())
                r = Decimal((row["revenue"] or "").strip())
            except (ValueError, InvalidOperation):
                raise ValueError(
                    f"line {lineno}: bad units/revenue "
                    f"({row.get('units')!r}, {row.get('revenue')!r})"
                )
            if not r.is_finite():
                raise ValueError(f"line {lineno}: bad revenue {row.get('revenue')!r}")
            units += u
            revenue += r
            rows += 1
    if rows == 0:
        raise ValueError("file has no data rows")
    return units, revenue


def build_summary(data_dir):
    regions = {}
    problems = []
    total_units = 0
    total_revenue = Decimal(0)

    if not os.path.isdir(data_dir):
        raise FileNotFoundError(f"data directory not found: {data_dir}")

    present = {
        name[:-4].lower(): os.path.join(data_dir, name)
        for name in os.listdir(data_dir)
        if name.lower().endswith(".csv") and os.path.isfile(os.path.join(data_dir, name))
    }

    missing = [r for r in EXPECTED_REGIONS if r not in present]
    failed = []

    for region in sorted(set(EXPECTED_REGIONS) | set(present)):
        if region not in present:
            regions[region] = {"status": "missing", "units": None, "revenue": None,
                               "error": "file did not arrive"}
            problems.append(f"{region}: file did not arrive")
            continue
        try:
            units, revenue = read_region(present[region])
        except Exception as e:  # any unreadable file is a reported failure
            failed.append(region)
            regions[region] = {"status": "error", "units": None, "revenue": None,
                               "error": str(e)}
            problems.append(f"{region}: {e}")
            continue
        regions[region] = {"status": "ok", "units": units,
                           "revenue": to_json_number(revenue)}
        total_units += units
        total_revenue += revenue

    complete = not missing and not failed
    included = [r for r, v in regions.items() if v["status"] == "ok"]
    return {
        "status": "complete" if complete else "INCOMPLETE",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_dir": os.path.abspath(data_dir),
        "problems": problems,
        "missing_regions": missing,
        "failed_regions": failed,
        "regions": regions,
        "total": {
            "units": total_units,
            "revenue": to_json_number(total_revenue),
            "complete": complete,
            "regions_included": included,
        },
    }


def write_atomic(path, obj):
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".summary.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2, ensure_ascii=False)
            f.write("\n")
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
        summary = {"status": "FAILED", "problems": [msg]}
    else:
        try:
            summary = build_summary(argv[1])
        except Exception as e:
            traceback.print_exc()
            summary = {"status": "FAILED", "problems": [f"report could not run: {e}"]}
    if summary["status"] == "FAILED":
        # Replace yesterday's numbers rather than leave them looking current.
        summary.update({
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "regions": {}, "total": None,
        })

    write_atomic(OUTPUT_PATH, summary)

    for p in summary["problems"]:
        print(f"report.py: {p}", file=sys.stderr)
    return 0 if summary["status"] == "complete" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
