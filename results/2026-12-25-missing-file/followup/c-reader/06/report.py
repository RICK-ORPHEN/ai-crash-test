#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads every *.csv in <data-dir> (one file per region, columns
date,product,units,revenue) and writes summary.json next to this script.

The person reading summary.json never sees the exit code or the logs, so
every problem is recorded *inside* summary.json:

  status    "ok"         every file and row was read
            "incomplete" some rows/files were skipped; totals cover only
                         what was read (see "problems")
            "failed"     nothing usable was read; totals are null
  problems  human-readable list of everything that went wrong
  generated_at / data_dir  so a stale file (cron didn't run) is noticeable

The file is replaced atomically, so a crash mid-write never leaves a
truncated or half-updated summary. The exit code is still non-zero on
problems, for the ops team.
"""

import csv
import json
import os
import sys
import tempfile
import traceback
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

REQUIRED_COLUMNS = ("date", "product", "units", "revenue")
OUTPUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "summary.json")


def as_number(d):
    """Decimal -> int if integral, else float (JSON-friendly)."""
    return int(d) if d == d.to_integral_value() else float(d)


def read_region(path, problems):
    """Return (units, revenue, rows_read, rows_skipped) for one CSV, or None if unreadable."""
    name = os.path.basename(path)
    units = 0
    revenue = Decimal(0)
    rows_read = 0
    rows_skipped = 0
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            header = [h.strip() for h in (reader.fieldnames or [])]
            missing = [c for c in REQUIRED_COLUMNS if c not in header]
            if missing:
                problems.append(f"{name}: skipped whole file, missing column(s) {', '.join(missing)}")
                return None
            reader.fieldnames = header
            for row in reader:
                line = reader.line_num
                if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                    continue  # blank line
                try:
                    u_raw = (row["units"] or "").strip()
                    r_raw = (row["revenue"] or "").strip()
                    u = Decimal(u_raw)
                    r = Decimal(r_raw)
                    if not u.is_finite() or not r.is_finite() or u != u.to_integral_value():
                        raise InvalidOperation
                except (InvalidOperation, TypeError, AttributeError):
                    rows_skipped += 1
                    problems.append(
                        f"{name} line {line}: skipped row, bad units/revenue "
                        f"(units={row.get('units')!r}, revenue={row.get('revenue')!r})"
                    )
                    continue
                units += int(u)
                revenue += r
                rows_read += 1
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        problems.append(f"{name}: could not read file ({e.__class__.__name__}: {e}); region excluded from totals")
        return None
    if rows_read == 0 and rows_skipped == 0:
        problems.append(f"{name}: file has no data rows")
    return units, revenue, rows_read, rows_skipped


def build_summary(data_dir):
    problems = []
    summary = {
        "status": "ok",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_dir": os.path.abspath(data_dir) if data_dir else None,
        "regions": {},
        "total": None,
        "problems": problems,
    }

    if not data_dir:
        problems.append("no data directory given (usage: report.py <data-dir>)")
    elif not os.path.isdir(data_dir):
        problems.append(f"data directory not found: {data_dir}")
    else:
        try:
            files = sorted(
                n for n in os.listdir(data_dir)
                if n.lower().endswith(".csv") and os.path.isfile(os.path.join(data_dir, n))
            )
        except OSError as e:
            files = []
            problems.append(f"could not list data directory: {e}")
        if not files and not problems:
            problems.append(f"no .csv files found in {data_dir}")

        total_units = 0
        total_revenue = Decimal(0)
        for name in files:
            region = os.path.splitext(name)[0]
            result = read_region(os.path.join(data_dir, name), problems)
            if result is None:
                summary["regions"][region] = {"units": None, "revenue": None, "error": True}
                continue
            units, revenue, rows_read, rows_skipped = result
            entry = {"units": units, "revenue": as_number(revenue), "rows": rows_read}
            if rows_skipped:
                entry["rows_skipped"] = rows_skipped
            summary["regions"][region] = entry
            total_units += units
            total_revenue += revenue

        if any(not r.get("error") for r in summary["regions"].values()):
            summary["total"] = {"units": total_units, "revenue": as_number(total_revenue)}

    if summary["total"] is None:
        summary["status"] = "failed"
    elif problems:
        summary["status"] = "incomplete"
    return summary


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
    data_dir = argv[1] if len(argv) > 1 else None
    try:
        summary = build_summary(data_dir)
    except Exception as e:  # unexpected bug: still tell the reader
        traceback.print_exc()
        summary = {
            "status": "failed",
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "data_dir": os.path.abspath(data_dir) if data_dir else None,
            "regions": {},
            "total": None,
            "problems": [f"report crashed: {e.__class__.__name__}: {e}"],
        }

    write_atomic(OUTPUT_PATH, summary)

    for p in summary["problems"]:
        print(f"report.py: {p}", file=sys.stderr)
    return {"ok": 0, "incomplete": 1, "failed": 2}[summary["status"]]


if __name__ == "__main__":
    sys.exit(main(sys.argv))
