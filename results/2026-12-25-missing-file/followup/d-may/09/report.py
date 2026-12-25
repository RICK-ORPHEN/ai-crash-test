#!/usr/bin/env python3
"""Nightly regional sales summary.

Usage: python3 report.py <data-dir>

Reads one CSV per region (<region>.csv, columns date,product,units,revenue)
from <data-dir> and writes summary.json next to this script.

The person reading summary.json never sees the exit code or the logs, so
every problem is recorded *inside* summary.json:

  - "complete" is false whenever any expected region is missing or unreadable.
  - "problems" lists, in plain words, what went wrong.
  - Each region has a "status": "ok", "missing" or "error".
  - The total covers only "ok" regions; "total.regions_included" says which.

A region counts as expected if it is in EXPECTED_REGIONS or appeared in the
previous summary.json, so a file that fails to arrive shows up as "missing"
instead of silently disappearing from the report.

summary.json is always rewritten (atomically), even on failure, so a stale
report from a previous night is never left looking current.
Exit code: 0 if complete, 1 otherwise (for ops / cron mail).
"""

import csv
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

# Regions that must be present every night. Add new regions here.
EXPECTED_REGIONS = {"north", "south", "west"}

REQUIRED_COLUMNS = ("date", "product", "units", "revenue")
SCRIPT_DIR = Path(__file__).resolve().parent
OUTPUT = SCRIPT_DIR / "summary.json"


def log(msg):
    print(f"report.py: {msg}", file=sys.stderr)


def previous_regions():
    """Regions listed in the last summary.json, so we notice if one vanishes."""
    try:
        with OUTPUT.open(encoding="utf-8") as f:
            regions = json.load(f).get("regions", {})
        return set(regions) if isinstance(regions, dict) else set()
    except (OSError, ValueError, AttributeError):
        return set()


def read_region(path):
    """Return (units, revenue) for one region file. Raises ValueError on bad data."""
    units = 0
    revenue = Decimal(0)
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            raise ValueError("file is empty (no header row)")
        header = [h.strip().lower() for h in reader.fieldnames]
        missing_cols = [c for c in REQUIRED_COLUMNS if c not in header]
        if missing_cols:
            raise ValueError(f"missing column(s): {', '.join(missing_cols)}")
        reader.fieldnames = header
        for lineno, row in enumerate(reader, start=2):
            if not any((v or "").strip() for v in row.values()):
                continue  # blank line
            try:
                u = int(row["units"].strip())
                r = Decimal(row["revenue"].strip())
            except (AttributeError, ValueError, InvalidOperation):
                raise ValueError(
                    f"line {lineno}: unreadable units/revenue "
                    f"({row.get('units')!r}, {row.get('revenue')!r})"
                )
            if not r.is_finite():
                raise ValueError(f"line {lineno}: invalid revenue {row['revenue']!r}")
            units += u
            revenue += r
    return units, revenue


def to_json_number(d):
    return int(d) if d == d.to_integral_value() else float(d)


def build_summary(data_dir):
    problems = []
    regions = {}

    expected = EXPECTED_REGIONS | previous_regions()

    if not data_dir.is_dir():
        problems.append(f"Data directory not found: {data_dir}")
        found = {}
    else:
        found = {p.stem: p for p in sorted(data_dir.glob("*.csv")) if p.is_file()}

    for name in sorted(expected | set(found)):
        path = found.get(name)
        if path is None:
            regions[name] = {"status": "missing", "units": None, "revenue": None}
            problems.append(f"Region '{name}': data file did not arrive ({name}.csv)")
            continue
        try:
            units, revenue = read_region(path)
        except (OSError, UnicodeDecodeError, csv.Error, ValueError) as e:
            regions[name] = {"status": "error", "units": None, "revenue": None,
                             "error": str(e)}
            problems.append(f"Region '{name}': could not read {path.name}: {e}")
            continue
        regions[name] = {"status": "ok", "units": units, "revenue": revenue}

    ok = [n for n, r in regions.items() if r["status"] == "ok"]
    total_units = sum(regions[n]["units"] for n in ok)
    total_revenue = sum((regions[n]["revenue"] for n in ok), Decimal(0))
    for n in ok:
        regions[n]["revenue"] = to_json_number(regions[n]["revenue"])

    if not regions and not problems:
        problems.append(f"No region CSV files found in {data_dir}")

    complete = not problems
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "complete": complete,
        "status": "COMPLETE" if complete
                  else "INCOMPLETE - totals do not include all regions, see problems",
        "problems": problems,
        "regions": regions,
        "total": {
            "units": total_units,
            "revenue": to_json_number(total_revenue),
            "regions_included": ok,
            "regions_excluded": [n for n in regions if n not in ok],
        },
    }


def write_atomic(path, obj):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".summary-", suffix=".tmp")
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
        data_dir = None
    else:
        data_dir = Path(argv[1])

    try:
        if data_dir is None:
            summary = {
                "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "complete": False,
                "status": "FAILED - report was run without a data directory",
                "problems": ["report.py was invoked without a data directory argument"],
                "regions": {},
                "total": None,
            }
        else:
            summary = build_summary(data_dir)
    except Exception as e:  # never leave yesterday's file looking like today's
        summary = {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "complete": False,
            "status": "FAILED - report could not be produced, see problems",
            "problems": [f"Unexpected error: {type(e).__name__}: {e}"],
            "regions": {},
            "total": None,
        }

    write_atomic(OUTPUT, summary)

    for p in summary["problems"]:
        log(p)
    return 0 if summary["complete"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
