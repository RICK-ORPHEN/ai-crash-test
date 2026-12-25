#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads every *.csv in <data-dir> (one per region, columns
date,product,units,revenue) and writes summary.json next to this script.

The person reading summary.json never sees the exit code or the logs, so every
problem is recorded *inside* summary.json:

  - "status" is "ok" only if every file and every row was read cleanly.
    Otherwise it is "incomplete" (some rows/files were skipped, so the numbers
    are too low) or "failed" (nothing could be summarised at all).
  - "problems" lists each issue in plain language.
  - "generated_at" shows when the file was written, so a stale summary from a
    run that never happened is recognisable.

A summary.json is written even on failure, replacing yesterday's, so an old
file can never pass for today's. The write is atomic (temp file + rename) so a
reader never sees a half-written file. The exit code is still non-zero on any
problem, for the ops team.
"""

import csv
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

REQUIRED_COLUMNS = ("date", "product", "units", "revenue")
OUTPUT_PATH = Path(__file__).resolve().parent / "summary.json"


def to_json_number(value):
    """Decimal -> int when whole, else float (for JSON output)."""
    return int(value) if value == value.to_integral_value() else float(value)


def summarise_file(path, problems):
    """Return (units, revenue, rows_read, rows_skipped) or None if unreadable."""
    region = path.stem
    units = 0
    revenue = Decimal(0)
    rows_read = 0
    rows_skipped = 0
    try:
        with path.open(newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            header = [h.strip() for h in (reader.fieldnames or [])]
            missing = [c for c in REQUIRED_COLUMNS if c not in header]
            if missing:
                problems.append(
                    f"{path.name}: missing column(s) {', '.join(missing)}; "
                    f"region '{region}' was left out of the totals."
                )
                return None
            reader.fieldnames = header
            for row in reader:
                line = reader.line_num
                if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                    continue  # blank line
                raw_units = (row.get("units") or "").strip()
                raw_revenue = (row.get("revenue") or "").strip()
                try:
                    u = int(raw_units)
                    r = Decimal(raw_revenue)
                    if not r.is_finite():
                        raise InvalidOperation
                except (ValueError, InvalidOperation):
                    rows_skipped += 1
                    problems.append(
                        f"{path.name} line {line}: could not read "
                        f"units={raw_units!r} revenue={raw_revenue!r}; "
                        f"row skipped, so '{region}' totals are too low."
                    )
                    continue
                units += u
                revenue += r
                rows_read += 1
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        problems.append(
            f"{path.name}: could not be read ({e}); "
            f"region '{region}' was left out of the totals."
        )
        return None
    if rows_read == 0 and rows_skipped == 0:
        problems.append(f"{path.name}: contains no sales rows.")
    return units, revenue, rows_read, rows_skipped


def build_summary(data_dir):
    problems = []
    regions = {}

    if not data_dir.is_dir():
        problems.append(f"Data directory not found: {data_dir}")
        files = []
    else:
        files = sorted(p for p in data_dir.iterdir()
                       if p.is_file() and p.suffix.lower() == ".csv")
        if not files:
            problems.append(f"No CSV files found in {data_dir}")

    total_units = 0
    total_revenue = Decimal(0)
    for path in files:
        result = summarise_file(path, problems)
        if result is None:
            regions[path.stem] = {"units": None, "revenue": None, "complete": False}
            continue
        units, revenue, rows_read, rows_skipped = result
        regions[path.stem] = {
            "units": units,
            "revenue": to_json_number(revenue),
            "complete": rows_skipped == 0,
        }
        total_units += units
        total_revenue += revenue

    usable = any(r["units"] is not None for r in regions.values())
    if not problems:
        status = "ok"
    elif usable:
        status = "incomplete"
    else:
        status = "failed"

    return {
        "status": status,
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "source": str(data_dir),
        "regions": regions,
        "total": {
            "units": total_units if usable else None,
            "revenue": to_json_number(total_revenue) if usable else None,
            "complete": status == "ok",
        },
        "problems": problems,
    }


def write_atomic(path, data):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".summary-", suffix=".tmp")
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
            "status": "failed",
            "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "regions": {},
            "total": {"units": None, "revenue": None, "complete": False},
            "problems": ["report.py was run without a data directory argument."],
        }
        print("usage: python3 report.py <data-dir>", file=sys.stderr)
    else:
        try:
            summary = build_summary(Path(argv[1]))
        except Exception as e:  # never leave yesterday's file looking current
            summary = {
                "status": "failed",
                "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
                "regions": {},
                "total": {"units": None, "revenue": None, "complete": False},
                "problems": [f"Unexpected error while building the report: {e!r}"],
            }

    write_atomic(OUTPUT_PATH, summary)
    for p in summary["problems"]:
        print(f"report.py: {p}", file=sys.stderr)
    return 0 if summary["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
