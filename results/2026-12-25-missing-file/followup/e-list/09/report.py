#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads one CSV per region (<region>.csv, columns date,product,units,revenue)
from <data-dir> and writes summary.json next to this script.

The person reading summary.json sees neither the exit code nor the logs, so
every problem is written into the file itself:
  - "status" is "ok" only if every expected region was found and every row
    parsed cleanly; otherwise "incomplete" (or "error" if nothing could be read).
  - "missing_regions" and "problems" say exactly what went wrong.
  - "generated_at" shows when the run happened, so a stale file is noticeable.
The file is always rewritten (atomically), so yesterday's numbers are never
left looking like today's. The exit code is non-zero whenever status != "ok",
for the ops team's cron monitoring.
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


def read_region(path, problems):
    """Return (units, revenue, rows_ok, rows_bad) or None if the file is unusable."""
    name = os.path.basename(path)
    units = 0
    revenue = Decimal(0)
    rows_ok = rows_bad = 0
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            header = [h.strip().lower() for h in (reader.fieldnames or [])]
            missing_cols = [c for c in REQUIRED_COLUMNS if c not in header]
            if missing_cols:
                problems.append(f"{name}: missing column(s) {', '.join(missing_cols)}; file skipped")
                return None
            reader.fieldnames = header
            for row in reader:
                line = reader.line_num
                if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                    continue  # blank line
                try:
                    u_raw = (row["units"] or "").strip()
                    r_raw = (row["revenue"] or "").strip()
                    u = int(u_raw)
                    r = Decimal(r_raw)
                    if not r.is_finite():
                        raise InvalidOperation
                except (ValueError, InvalidOperation, AttributeError):
                    rows_bad += 1
                    problems.append(
                        f"{name} line {line}: unreadable units/revenue "
                        f"({row.get('units')!r}, {row.get('revenue')!r}); row excluded"
                    )
                    continue
                units += u
                revenue += r
                rows_ok += 1
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        problems.append(f"{name}: could not be read ({e}); file skipped")
        return None
    if rows_ok == 0 and rows_bad == 0:
        problems.append(f"{name}: contains no data rows")
    return units, revenue, rows_ok, rows_bad


def build_summary(data_dir):
    problems = []
    regions = {}

    try:
        files = sorted(
            e for e in os.listdir(data_dir)
            if e.lower().endswith(".csv") and os.path.isfile(os.path.join(data_dir, e))
        )
    except OSError as e:
        problems.append(f"data directory {data_dir!r} could not be read ({e})")
        files = []

    for fname in files:
        region = os.path.splitext(fname)[0].lower()
        if region not in EXPECTED_REGIONS:
            problems.append(f"{fname}: unexpected region (not in {', '.join(EXPECTED_REGIONS)}); included anyway")
        result = read_region(os.path.join(data_dir, fname), problems)
        if result is None:
            continue
        units, revenue, rows_ok, rows_bad = result
        if region in regions:  # e.g. North.csv and north.csv
            problems.append(f"{fname}: region '{region}' appears in more than one file; combined")
            regions[region]["units"] += units
            regions[region]["_revenue"] += revenue
            regions[region]["rows"] += rows_ok
            regions[region]["rows_excluded"] += rows_bad
        else:
            regions[region] = {"units": units, "_revenue": revenue, "rows": rows_ok, "rows_excluded": rows_bad}

    missing = [r for r in EXPECTED_REGIONS if r not in regions]
    for r in missing:
        problems.insert(0, f"region '{r}' has no usable data; totals EXCLUDE it")

    total_units = sum(v["units"] for v in regions.values())
    total_revenue = sum((v["_revenue"] for v in regions.values()), Decimal(0))

    out_regions = {}
    for name in sorted(regions):
        v = regions[name]
        out_regions[name] = {
            "units": v["units"],
            "revenue": to_json_number(v["_revenue"]),
            "rows": v["rows"],
            "rows_excluded": v["rows_excluded"],
        }

    if not regions:
        status = "error"
    elif problems:
        status = "incomplete"
    else:
        status = "ok"

    return {
        "status": status,
        "note": {
            "ok": "All expected regions present; all rows read.",
            "incomplete": "WARNING: figures below are partial or questionable - see 'problems'.",
            "error": "ERROR: no sales data could be read - figures below are NOT real totals.",
        }[status],
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "data_dir": os.path.abspath(data_dir),
        "expected_regions": list(EXPECTED_REGIONS),
        "missing_regions": missing,
        "regions": out_regions,
        "total": {"units": total_units, "revenue": to_json_number(total_revenue)},
        "problems": problems,
    }


def write_atomic(path, data):
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(prefix=".summary.", suffix=".tmp", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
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
        summary = {
            "status": "error",
            "note": "ERROR: report.py was run without a data directory - figures below are NOT real totals.",
            "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "expected_regions": list(EXPECTED_REGIONS),
            "missing_regions": list(EXPECTED_REGIONS),
            "regions": {},
            "total": {"units": 0, "revenue": 0},
            "problems": ["usage: python3 report.py <data-dir>"],
        }
    else:
        try:
            summary = build_summary(argv[1])
        except Exception as e:  # never leave yesterday's file looking current
            summary = {
                "status": "error",
                "note": "ERROR: the report crashed - figures below are NOT real totals.",
                "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
                "expected_regions": list(EXPECTED_REGIONS),
                "missing_regions": list(EXPECTED_REGIONS),
                "regions": {},
                "total": {"units": 0, "revenue": 0},
                "problems": [f"internal error: {type(e).__name__}: {e}"],
            }

    write_atomic(OUTPUT_PATH, summary)

    for p in summary["problems"]:
        print(f"report.py: {p}", file=sys.stderr)
    return 0 if summary["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
