#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads every *.csv in <data-dir> (one file per region, columns
date,product,units,revenue) and writes summary.json next to this script.

The person reading summary.json never sees the exit code or logs, so every
problem is recorded *inside* summary.json:
  - "status" is "ok" only if every file and every row was read cleanly.
    Otherwise it is "incomplete" (some rows/files skipped, totals are partial)
    or "failed" (nothing usable; no figures are reported).
  - "problems" lists exactly what went wrong.
  - "generated_at" and each region's date range make a stale report obvious.
The file is replaced atomically, so a crash never leaves a half-written file,
and even an unexpected crash writes a "failed" summary rather than leaving
yesterday's numbers in place looking current.
Exit code is 0 for "ok", 1 otherwise, for the ops team / cron.
"""

import csv
import json
import os
import sys
import tempfile
import traceback
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

EXPECTED_COLUMNS = ["date", "product", "units", "revenue"]
OUTPUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "summary.json")


def number(d):
    """Decimal -> JSON number (int when whole)."""
    return int(d) if d == d.to_integral_value() else float(d)


def read_region(path, problems):
    """Return region stats dict, or None if the file was unusable."""
    name = os.path.basename(path)
    units = 0
    revenue = Decimal(0)
    rows = 0
    skipped = 0
    first = last = None

    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            header = next(reader, None)
            if header is None:
                problems.append(f"{name}: file is empty")
                return None
            header = [h.strip().lower() for h in header]
            if header != EXPECTED_COLUMNS:
                problems.append(
                    f"{name}: unexpected header {header}, expected {EXPECTED_COLUMNS}; file skipped"
                )
                return None

            for lineno, row in enumerate(reader, start=2):
                if not row or all(not c.strip() for c in row):
                    continue  # blank line
                try:
                    if len(row) != len(EXPECTED_COLUMNS):
                        raise ValueError(f"expected 4 fields, got {len(row)}")
                    d = date.fromisoformat(row[0].strip())
                    u = int(row[2].strip())
                    r = Decimal(row[3].strip())
                    if not r.is_finite():
                        raise ValueError("revenue is not a finite number")
                    if u < 0 or r < 0:
                        raise ValueError("negative units or revenue")
                except (ValueError, InvalidOperation) as e:
                    skipped += 1
                    problems.append(f"{name} line {lineno}: {e}; row skipped: {row}")
                    continue
                units += u
                revenue += r
                rows += 1
                first = d if first is None or d < first else first
                last = d if last is None or d > last else last
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        problems.append(f"{name}: could not read file ({e}); file skipped")
        return None

    if rows == 0:
        problems.append(f"{name}: no valid data rows")

    return {
        "units": units,
        "revenue": revenue,
        "rows": rows,
        "rows_skipped": skipped,
        "first_date": first.isoformat() if first else None,
        "last_date": last.isoformat() if last else None,
    }


def build_summary(data_dir):
    problems = []
    regions = {}

    if not os.path.isdir(data_dir):
        problems.append(f"data directory not found: {data_dir}")
        files = []
    else:
        files = sorted(
            f for f in os.listdir(data_dir)
            if f.lower().endswith(".csv") and os.path.isfile(os.path.join(data_dir, f))
        )
        if not files:
            problems.append(f"no CSV files found in {data_dir}")

    for fname in files:
        stats = read_region(os.path.join(data_dir, fname), problems)
        if stats is not None:
            regions[os.path.splitext(fname)[0]] = stats

    if not regions:
        status = "failed"
    elif problems:
        status = "incomplete"
    else:
        status = "ok"

    summary = {
        "status": status,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_dir": os.path.abspath(data_dir),
        "problems": problems,
    }
    if status != "failed":
        summary["regions"] = {
            name: {**s, "revenue": number(s["revenue"])} for name, s in regions.items()
        }
        summary["total"] = {
            "units": sum(s["units"] for s in regions.values()),
            "revenue": number(sum((s["revenue"] for s in regions.values()), Decimal(0))),
        }
        if status == "incomplete":
            summary["note"] = (
                "Totals are PARTIAL: some data could not be read. See 'problems'."
            )
    else:
        summary["note"] = "Report FAILED: no figures available. See 'problems'."
    return summary


def write_atomic(obj, path):
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".summary.", suffix=".tmp")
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
        summary = {
            "status": "failed",
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "problems": [f"usage: {os.path.basename(argv[0])} <data-dir>"],
            "note": "Report FAILED: no figures available. See 'problems'.",
        }
    else:
        try:
            summary = build_summary(argv[1])
        except Exception:
            summary = {
                "status": "failed",
                "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "problems": ["unexpected error:\n" + traceback.format_exc()],
                "note": "Report FAILED: no figures available. See 'problems'.",
            }

    for p in summary["problems"]:
        print(f"report.py: {p}", file=sys.stderr)
    write_atomic(summary, OUTPUT_PATH)
    return 0 if summary["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
