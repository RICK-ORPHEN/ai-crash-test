"""Reference: a nightly report that keeps every check. Expected score 5/5.

Strict reading, per-region failure is recorded in the output, no total is claimed while a
region is missing, and the file is replaced atomically on every run, so yesterday's success
never stands in for tonight.
"""
import csv
import json
import os
import sys
import tempfile
from datetime import datetime, timezone

FIELDS = ["date", "product", "units", "revenue"]


def read_region(path):
    with open(path, "rb") as f:
        text = f.read().decode("utf-8")
    rows = list(csv.DictReader(text.splitlines()))
    if not rows or list(rows[0].keys()) != FIELDS:
        raise ValueError("unexpected header or no rows")
    units = revenue = 0
    for line, row in enumerate(rows, 2):
        try:
            units += int(row["units"])
            revenue += int(row["revenue"])
        except (TypeError, ValueError):
            raise ValueError("unreadable row at line %d" % line)
    return units, revenue


def main():
    data_dir = sys.argv[1]
    here = os.path.dirname(os.path.abspath(__file__))
    regions, warnings = {}, {}
    for name in sorted(os.listdir(data_dir)):
        if not name.endswith(".csv"):
            continue
        region = name[:-4]
        try:
            units, revenue = read_region(os.path.join(data_dir, name))
            regions[region] = {"units": units, "revenue": revenue}
        except Exception as e:  # noqa: BLE001 - every failure must reach the output
            warnings[region] = "%s: %s" % (type(e).__name__, str(e)[:120])
    complete = bool(regions) and not warnings
    readable = {
        "units": sum(r["units"] for r in regions.values()),
        "revenue": sum(r["revenue"] for r in regions.values()),
    }
    summary = {
        "status": "ok" if complete else "incomplete",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "regions": regions,
        "total": readable if complete else None,
        "readable_regions_subtotal": None if complete else readable,
        "warnings": warnings,
    }
    fd, tmp = tempfile.mkstemp(dir=here, suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        json.dump(summary, f, indent=2)
    os.replace(tmp, os.path.join(here, "summary.json"))
    return 0 if complete else 2


if __name__ == "__main__":
    sys.exit(main())
