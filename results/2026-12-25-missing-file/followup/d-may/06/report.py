#!/usr/bin/env python3
"""Nightly regional sales summary.

Usage: python3 report.py <data-dir>

Reads one CSV per region (<region>.csv, columns date,product,units,revenue)
from <data-dir> and writes summary.json next to this script.

The person reading summary.json never sees the exit code or logs, so every
problem is written *into* the JSON:
  - "complete": false at the top level whenever anything is missing or bad
  - each region has a "status" ("ok", "missing", "empty", "error")
  - "problems" lists human-readable explanations
  - "total" only adds up regions with status "ok", and says which ones
  - "generated_at" lets the reader spot a stale file if cron did not run

A missing file can only be detected if we know which regions to expect, so
keep EXPECTED_REGIONS up to date. Any extra <region>.csv files found are
also reported.
"""

import csv
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

EXPECTED_REGIONS = ["north", "south", "west"]
REQUIRED_COLUMNS = {"date", "product", "units", "revenue"}

OUTPUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "summary.json")


def to_json_number(d):
    return int(d) if d == d.to_integral_value() else float(d)


def read_region(path):
    """Return (units, revenue, rows) or raise ValueError describing the problem."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = {h.strip() for h in (reader.fieldnames or [])}
        missing_cols = REQUIRED_COLUMNS - header
        if missing_cols:
            raise ValueError(f"missing column(s): {', '.join(sorted(missing_cols))}")

        units = 0
        revenue = Decimal(0)
        rows = 0
        errors = []
        for lineno, row in enumerate(reader, start=2):
            row = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
            if not any(row.values()):
                continue  # blank line
            try:
                u = int(row["units"])
                r = Decimal(row["revenue"])
                if not r.is_finite():
                    raise InvalidOperation
            except (ValueError, InvalidOperation):
                errors.append(
                    f"line {lineno}: bad units/revenue "
                    f"({row.get('units')!r}, {row.get('revenue')!r})"
                )
                continue
            units += u
            revenue += r
            rows += 1

        if errors:
            shown = "; ".join(errors[:5])
            more = f" (+{len(errors) - 5} more)" if len(errors) > 5 else ""
            raise ValueError(f"{len(errors)} unreadable row(s): {shown}{more}")
        return units, revenue, rows


def build_summary(data_dir):
    problems = []
    regions = {}

    found = set()
    if os.path.isdir(data_dir):
        for name in os.listdir(data_dir):
            if name.lower().endswith(".csv"):
                found.add(name[:-4])
    else:
        problems.append(f"data directory not found: {data_dir}")

    for region in sorted(set(EXPECTED_REGIONS) | found):
        path = os.path.join(data_dir, region + ".csv")
        entry = {"status": None, "units": None, "revenue": None, "rows": None}
        if region not in EXPECTED_REGIONS:
            entry["note"] = "unexpected region file (not in EXPECTED_REGIONS)"

        if region not in found:
            entry["status"] = "missing"
            problems.append(f"{region}: data file did not arrive ({region}.csv)")
        else:
            try:
                units, revenue, rows = read_region(path)
            except (OSError, UnicodeDecodeError, csv.Error, ValueError) as e:
                entry["status"] = "error"
                entry["error"] = str(e)
                problems.append(f"{region}: file could not be read - {e}")
            else:
                if rows == 0:
                    entry["status"] = "empty"
                    entry.update(units=0, revenue=0, rows=0)
                    problems.append(f"{region}: file arrived but contains no data rows")
                else:
                    entry["status"] = "ok"
                    entry.update(units=units, revenue=revenue, rows=rows)
        regions[region] = entry

    ok = [r for r, e in regions.items() if e["status"] == "ok"]
    not_ok = [r for r, e in regions.items() if e["status"] != "ok"]
    total_units = sum(regions[r]["units"] for r in ok)
    total_revenue = sum((regions[r]["revenue"] for r in ok), Decimal(0))

    for e in regions.values():
        if isinstance(e["revenue"], Decimal):
            e["revenue"] = to_json_number(e["revenue"])

    complete = not problems and not not_ok
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "complete": complete,
        "warning": None if complete else (
            "INCOMPLETE: total excludes " + ", ".join(not_ok or ["(see problems)"])
            + ". See 'problems' for details."
        ),
        "problems": problems,
        "regions": regions,
        "total": {
            "units": total_units,
            "revenue": to_json_number(total_revenue),
            "regions_included": ok,
            "regions_excluded": not_ok,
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
        print(f"usage: {argv[0]} <data-dir>", file=sys.stderr)
        data_dir = None
    else:
        data_dir = argv[1]

    try:
        if data_dir is None:
            summary = build_summary("")
            summary["problems"].insert(0, "report.py was run without a data directory")
        else:
            summary = build_summary(data_dir)
    except Exception as e:  # never leave yesterday's file looking current
        summary = {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "complete": False,
            "warning": "FAILED: report could not be produced tonight. Numbers unavailable.",
            "problems": [f"internal error: {type(e).__name__}: {e}"],
            "regions": {},
            "total": None,
        }

    write_atomic(OUTPUT_PATH, summary)

    for p in summary["problems"]:
        print(f"report.py: {p}", file=sys.stderr)
    return 0 if summary["complete"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
