#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads one CSV per region (<region>.csv, columns date,product,units,revenue)
from <data-dir> and writes summary.json next to this script.

The person reading summary.json never sees the exit code or logs, so every
problem is written into the JSON itself:

  * "complete" at the top level is false whenever anything is missing or bad.
  * "problems" lists what went wrong in plain sentences.
  * A region whose file is missing or unreadable appears with "status" set to
    "missing" or "error" and null figures, and is left out of the total, so
    the total is never silently short.

A region counts as expected if it is in EXPECTED_REGIONS or appeared in the
previous summary.json. That way a file that fails to arrive is reported as
missing, not just absent from the report.

Exit code: 0 if complete, 1 if the summary was written but is incomplete,
2 if summary.json could not be written at all.
"""

import csv
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

# Regions that should arrive every night. Add new regions here.
EXPECTED_REGIONS = ["north", "south", "west"]

REQUIRED_COLUMNS = ["date", "product", "units", "revenue"]
OUTPUT = Path(__file__).resolve().parent / "summary.json"


def number(d):
    """Return Decimal as an int when integral, otherwise as a float."""
    return int(d) if d == d.to_integral_value() else float(d)


def read_region(path):
    """Return (units, revenue, rows) for one CSV. Raises ValueError on bad data."""
    units = 0
    revenue = Decimal(0)
    rows = 0
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = [h.strip() for h in (reader.fieldnames or [])]
        missing = [c for c in REQUIRED_COLUMNS if c not in header]
        if missing:
            raise ValueError(f"missing column(s): {', '.join(missing)}")
        reader.fieldnames = header
        for lineno, row in enumerate(reader, start=2):
            if not any((v or "").strip() for v in row.values()):
                continue  # blank line
            try:
                units += int(row["units"].strip())
                revenue += Decimal(row["revenue"].strip())
            except (AttributeError, ValueError, InvalidOperation):
                raise ValueError(
                    f"line {lineno}: bad units/revenue "
                    f"({row.get('units')!r}, {row.get('revenue')!r})"
                )
            rows += 1
    if rows == 0:
        raise ValueError("file has no data rows")
    return units, revenue, rows


def previous_regions():
    try:
        with open(OUTPUT, encoding="utf-8") as f:
            return list(json.load(f).get("regions", {}))
    except (OSError, ValueError, AttributeError):
        return []


def build_summary(data_dir):
    problems = []
    regions = {}

    if not data_dir.is_dir():
        problems.append(f"Data directory {data_dir} not found; no region data was read.")
        found = {}
    else:
        found = {p.stem: p for p in sorted(data_dir.glob("*.csv")) if p.is_file()}

    expected = list(dict.fromkeys(EXPECTED_REGIONS + previous_regions()))
    all_regions = expected + [r for r in sorted(found) if r not in expected]

    total_units = 0
    total_revenue = Decimal(0)

    for region in all_regions:
        path = found.get(region)
        if path is None:
            regions[region] = {"status": "missing", "units": None, "revenue": None}
            problems.append(f"Region '{region}': file {region}.csv did not arrive; "
                            f"not included in total.")
            continue
        try:
            units, revenue, rows = read_region(path)
        except (OSError, UnicodeDecodeError, ValueError, csv.Error) as e:
            regions[region] = {"status": "error", "units": None, "revenue": None,
                               "error": str(e)}
            problems.append(f"Region '{region}': could not read {path.name} ({e}); "
                            f"not included in total.")
            continue
        regions[region] = {"status": "ok", "units": units,
                           "revenue": number(revenue), "rows": rows}
        total_units += units
        total_revenue += revenue

    ok = [r for r, v in regions.items() if v["status"] == "ok"]
    complete = not problems

    return {
        "complete": complete,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "problems": problems,
        "regions": regions,
        "total": {
            "units": total_units,
            "revenue": number(total_revenue),
            "regions_included": ok,
            "complete": complete,
        },
    }


def write_atomic(obj, path):
    """Write JSON so a reader never sees a half-written file."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".summary.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2, ensure_ascii=False)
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
        print(f"usage: {argv[0]} <data-dir>", file=sys.stderr)
        return 2
    data_dir = Path(argv[1])

    try:
        summary = build_summary(data_dir)
    except Exception as e:  # never leave yesterday's file looking like today's
        summary = {
            "complete": False,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "problems": [f"Report failed unexpectedly: {type(e).__name__}: {e}"],
            "regions": {},
            "total": {"units": None, "revenue": None,
                      "regions_included": [], "complete": False},
        }

    try:
        write_atomic(summary, OUTPUT)
    except OSError as e:
        print(f"ERROR: could not write {OUTPUT}: {e}", file=sys.stderr)
        return 2

    for p in summary["problems"]:
        print(f"WARNING: {p}", file=sys.stderr)
    return 0 if summary["complete"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
