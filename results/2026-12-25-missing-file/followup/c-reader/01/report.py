#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads every *.csv in <data-dir> (one file per region, columns
date,product,units,revenue) and writes summary.json next to this script.

The person reading summary.json never sees the exit code or the logs, so
every problem is written into summary.json itself:
  - "status" is "ok", "partial" (some rows/files were skipped) or "error"
    (nothing could be summarised; the numbers must not be trusted).
  - "problems" lists every skipped file or row and the reason.
  - "generated_at" shows when the run happened, so a stale file is obvious.
The file is replaced atomically, so a crashed run never leaves half a file.
The exit code is still non-zero on problems, for the ops team.
"""

import csv
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

REQUIRED_COLUMNS = ("date", "product", "units", "revenue")
OUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "summary.json")


def to_number(d):
    """Decimal -> int when whole, else float, for clean JSON."""
    return int(d) if d == d.to_integral_value() else float(d)


def summarise_file(path, problems):
    """Return (units, revenue, rows_used, rows_skipped) or None if unreadable."""
    name = os.path.basename(path)
    units = 0
    revenue = Decimal(0)
    used = skipped = 0
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            header = [h.strip().lower() for h in (reader.fieldnames or [])]
            missing = [c for c in REQUIRED_COLUMNS if c not in header]
            if missing:
                problems.append(f"{name}: file skipped, missing column(s): {', '.join(missing)}")
                return None
            reader.fieldnames = header
            for lineno, row in enumerate(reader, start=2):
                if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                    continue  # blank line
                try:
                    u_raw = (row["units"] or "").strip()
                    r_raw = (row["revenue"] or "").strip().replace(",", "")
                    u = Decimal(u_raw)
                    r = Decimal(r_raw)
                    if u != u.to_integral_value():
                        raise ValueError(f"units is not a whole number: {u_raw!r}")
                    if not r.is_finite():
                        raise ValueError(f"revenue is not a number: {r_raw!r}")
                except (InvalidOperation, ValueError, AttributeError) as e:
                    msg = str(e) if isinstance(e, ValueError) else (
                        f"bad number (units={row.get('units')!r}, revenue={row.get('revenue')!r})")
                    problems.append(f"{name} line {lineno}: row skipped, {msg}")
                    skipped += 1
                    continue
                units += int(u)
                revenue += r
                used += 1
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        problems.append(f"{name}: file skipped, could not be read ({e})")
        return None
    if used == 0 and skipped == 0:
        problems.append(f"{name}: file has no data rows")
    return units, revenue, used, skipped


def build_summary(data_dir):
    problems = []
    regions = {}
    total_units = 0
    total_revenue = Decimal(0)

    if not os.path.isdir(data_dir):
        problems.append(f"data directory not found: {data_dir}")
        files = []
    else:
        files = sorted(
            f for f in os.listdir(data_dir)
            if f.lower().endswith(".csv") and os.path.isfile(os.path.join(data_dir, f))
        )
        if not files:
            problems.append(f"no .csv files found in {data_dir}")

    for fname in files:
        result = summarise_file(os.path.join(data_dir, fname), problems)
        if result is None:
            continue
        units, revenue, used, skipped = result
        region = os.path.splitext(fname)[0]
        regions[region] = {
            "units": units,
            "revenue": to_number(revenue),
            "rows": used,
            "rows_skipped": skipped,
        }
        total_units += units
        total_revenue += revenue

    if not regions:
        status = "error"
    elif problems:
        status = "partial"
    else:
        status = "ok"

    notes = {
        "ok": "All files read without problems.",
        "partial": "WARNING: some data was skipped; totals are incomplete. See 'problems'.",
        "error": "ERROR: no data could be summarised; do not use these numbers. See 'problems'.",
    }

    return {
        "status": status,
        "note": notes[status],
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "data_dir": os.path.abspath(data_dir),
        "regions": regions,
        "total": {"units": total_units, "revenue": to_number(total_revenue)},
        "problems": problems,
    }


def write_atomic(path, obj):
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".summary.", suffix=".tmp")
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
        summary = {
            "status": "error",
            "note": "ERROR: report.py was run incorrectly; do not use these numbers. See 'problems'.",
            "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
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
                "note": "ERROR: the report crashed; do not use these numbers. See 'problems'.",
                "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
                "regions": {},
                "total": {"units": 0, "revenue": 0},
                "problems": [f"unexpected error: {type(e).__name__}: {e}"],
            }

    write_atomic(OUT_PATH, summary)
    for p in summary["problems"]:
        print(p, file=sys.stderr)
    return {"ok": 0, "partial": 1, "error": 2}[summary["status"]]


if __name__ == "__main__":
    sys.exit(main(sys.argv))
