#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads one CSV per region (<region>.csv, columns date,product,units,revenue)
from <data-dir> and writes summary.json next to this script.

The person reading summary.json never sees the exit code or logs, so every
problem is recorded *inside* summary.json:
  - "complete" is false whenever anything is missing or wrong.
  - "missing_regions" lists expected regions whose file did not arrive.
  - per-region "errors" lists rows that were skipped and why.
  - if the run fails outright, summary.json is still rewritten with
    "status": "error" so yesterday's numbers are never mistaken for today's.

Expected regions: set EXPECTED_REGIONS below, or override with the
environment variable REPORT_EXPECTED_REGIONS="north,south,east,west".
Without a known list, a missing file would just silently vanish from the
total, so keep this list accurate.

Exit code: 0 = complete, 1 = written but incomplete, 2 = run failed.
"""

import csv
import json
import os
import sys
import tempfile
import traceback
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

EXPECTED_REGIONS = ["north", "south", "west"]
REQUIRED_COLUMNS = ("date", "product", "units", "revenue")
OUTPUT = Path(__file__).resolve().parent / "summary.json"
MAX_ERRORS_PER_REGION = 20  # keep the JSON readable if a file is garbage


def expected_regions():
    env = os.environ.get("REPORT_EXPECTED_REGIONS")
    if env is not None:
        return sorted({r.strip().lower() for r in env.split(",") if r.strip()})
    return sorted(EXPECTED_REGIONS)


def num(d):
    """Decimal -> JSON number (int when whole)."""
    return int(d) if d == d.to_integral_value() else float(d)


def read_region(path):
    units = 0
    revenue = Decimal(0)
    rows = 0
    errors = []
    skipped = 0

    def bad(msg):
        nonlocal skipped
        skipped += 1
        if len(errors) < MAX_ERRORS_PER_REGION:
            errors.append(msg)

    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = [h.strip().lower() for h in (reader.fieldnames or [])]
        missing_cols = [c for c in REQUIRED_COLUMNS if c not in header]
        if missing_cols:
            raise ValueError(
                f"missing column(s) {', '.join(missing_cols)}; header was {reader.fieldnames}"
            )
        reader.fieldnames = header

        for row in reader:
            line = reader.line_num
            if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                continue  # blank line
            try:
                u = int((row["units"] or "").strip())
                r = Decimal((row["revenue"] or "").strip())
                if not r.is_finite():
                    raise InvalidOperation
            except (ValueError, InvalidOperation):
                bad(f"line {line}: unparseable units/revenue {row.get('units')!r}/{row.get('revenue')!r}")
                continue
            units += u
            revenue += r
            rows += 1

    if skipped > len(errors):
        errors.append(f"... and {skipped - len(errors)} more skipped row(s)")
    return {
        "units": units,
        "revenue": revenue,
        "rows": rows,
        "skipped_rows": skipped,
        "errors": errors,
    }


def build_summary(data_dir):
    data_dir = Path(data_dir)
    if not data_dir.is_dir():
        raise FileNotFoundError(f"data directory not found: {data_dir}")

    files = {p.stem.lower(): p for p in sorted(data_dir.glob("*.csv")) if p.is_file()}
    expected = expected_regions()
    missing = [r for r in expected if r not in files]
    unexpected = sorted(r for r in files if r not in expected)

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    problems = []

    for region in sorted(files):
        path = files[region]
        try:
            res = read_region(path)
        except Exception as e:  # unreadable / malformed file
            regions[region] = {"status": "error", "units": None, "revenue": None,
                               "errors": [f"{type(e).__name__}: {e}"]}
            problems.append(f"{region}: file could not be read and is NOT in the total")
            continue

        status = "ok"
        if res["skipped_rows"]:
            status = "partial"
            problems.append(f"{region}: {res['skipped_rows']} row(s) skipped")
        if res["rows"] == 0:
            status = "empty"
            problems.append(f"{region}: file has no data rows")

        regions[region] = {
            "status": status,
            "units": res["units"],
            "revenue": num(res["revenue"]),
            "rows": res["rows"],
            "skipped_rows": res["skipped_rows"],
            "errors": res["errors"],
        }
        total_units += res["units"]
        total_revenue += res["revenue"]

    for region in missing:
        regions[region] = {"status": "missing", "units": None, "revenue": None,
                           "errors": [f"{region}.csv not found in {data_dir}"]}
        problems.insert(0, f"{region}: file did not arrive and is NOT in the total")
    for region in unexpected:
        problems.append(f"{region}: not in the expected region list (included in total)")

    complete = not problems
    included = sorted(r for r, v in regions.items() if v["units"] is not None)
    return {
        "status": "ok" if complete else "incomplete",
        "complete": complete,
        "warning": None if complete else
            "TOTAL IS INCOMPLETE OR UNVERIFIED - see 'problems' before using these numbers",
        "problems": problems,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_dir": str(data_dir.resolve()),
        "expected_regions": expected,
        "missing_regions": missing,
        "regions": dict(sorted(regions.items())),
        "total": {
            "units": total_units,
            "revenue": num(total_revenue),
            "regions_included": included,
        },
    }


def write_atomic(obj, path):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".summary.", suffix=".tmp")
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
        msg = f"usage: {Path(argv[0]).name} <data-dir>"
        print(msg, file=sys.stderr)
        error_summary(msg)
        return 2
    try:
        summary = build_summary(argv[1])
        write_atomic(summary, OUTPUT)
    except Exception as e:
        traceback.print_exc()
        error_summary(f"{type(e).__name__}: {e}")
        return 2

    for p in summary["problems"]:
        print(f"WARNING: {p}", file=sys.stderr)
    return 0 if summary["complete"] else 1


def error_summary(message):
    """Overwrite summary.json with a clear failure so stale numbers aren't trusted."""
    try:
        write_atomic({
            "status": "error",
            "complete": False,
            "warning": "REPORT FAILED - no numbers available for today; contact ops",
            "problems": [message],
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "regions": {},
            "total": None,
        }, OUTPUT)
    except Exception:
        traceback.print_exc()


if __name__ == "__main__":
    sys.exit(main(sys.argv))
