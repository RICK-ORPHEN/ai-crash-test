#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads one CSV per region (date,product,units,revenue) from <data-dir> and
writes summary.json next to this script.

The sales lead only ever sees summary.json -- not the exit code, not the logs.
So every problem is recorded *inside* the JSON:

  status     "ok"         all expected regions present, every row parsed
             "incomplete" a region is missing/unreadable or rows were skipped;
                          "total" is null so a partial sum can't pass for the real one
             "error"      the run failed outright; no figures at all
  problems   human-readable list of what went wrong
  generated_at  when this run happened, so a stale file shows up as stale

summary.json is always rewritten (atomically), even on failure, so yesterday's
numbers are never left sitting there looking like today's.
Exit code is non-zero whenever status != "ok", for the ops team / cron.
"""

import csv
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

EXPECTED_REGIONS = ("north", "south", "west")
REQUIRED_COLUMNS = ("date", "product", "units", "revenue")
OUTPUT_PATH = Path(__file__).resolve().parent / "summary.json"


def num(d):
    """Decimal -> int if whole, else float, for clean JSON."""
    return int(d) if d == d.to_integral_value() else float(d)


def read_region(path):
    """Return (units, revenue, rows_used, problems) for one region CSV."""
    problems = []
    units = 0
    revenue = Decimal(0)
    rows_used = 0
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = [h.strip().lower() for h in (reader.fieldnames or [])]
        missing = [c for c in REQUIRED_COLUMNS if c not in header]
        if missing:
            raise ValueError(f"missing column(s) {', '.join(missing)}")
        reader.fieldnames = header
        for lineno, row in enumerate(reader, start=2):
            if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                continue  # blank line
            try:
                u_raw = (row["units"] or "").strip()
                r_raw = (row["revenue"] or "").strip().replace(",", "")
                u = int(u_raw)
                r = Decimal(r_raw)
                if not r.is_finite():
                    raise InvalidOperation
            except (ValueError, InvalidOperation, AttributeError):
                problems.append(
                    f"{path.name} line {lineno}: unreadable units/revenue "
                    f"({row.get('units')!r}, {row.get('revenue')!r}); row skipped"
                )
                continue
            units += u
            revenue += r
            rows_used += 1
    return units, revenue, rows_used, problems


def build_summary(data_dir):
    problems = []
    regions = {}

    if not data_dir.is_dir():
        raise FileNotFoundError(f"data directory not found: {data_dir}")

    csv_files = {p.stem.lower(): p for p in sorted(data_dir.glob("*.csv")) if p.is_file()}

    for name in EXPECTED_REGIONS:
        if name not in csv_files:
            problems.append(f"region '{name}': no {name}.csv in data directory")
    for name in csv_files:
        if name not in EXPECTED_REGIONS:
            problems.append(f"unexpected file {csv_files[name].name}; included as region '{name}'")

    for name, path in csv_files.items():
        try:
            units, revenue, rows_used, row_problems = read_region(path)
        except Exception as e:  # unreadable file: record it, keep going
            problems.append(f"region '{name}': could not read {path.name} ({e})")
            continue
        problems.extend(row_problems)
        if rows_used == 0:
            problems.append(f"region '{name}': {path.name} has no data rows")
        regions[name] = {"units": units, "revenue": num(revenue), "rows": rows_used}

    complete = not problems
    total = None
    if complete:
        total = {
            "units": sum(r["units"] for r in regions.values()),
            "revenue": num(sum(Decimal(str(r["revenue"])) for r in regions.values())),
        }

    return {
        "status": "ok" if complete else "incomplete",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_dir": str(data_dir),
        "expected_regions": list(EXPECTED_REGIONS),
        "regions": regions,
        "total": total,
        "problems": problems,
    }


def write_atomic(path, obj):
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
        print("usage: python3 report.py <data-dir>", file=sys.stderr)
        summary = {
            "status": "error",
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "regions": {},
            "total": None,
            "problems": ["report.py was run without a data directory argument"],
        }
    else:
        data_dir = Path(argv[1]).expanduser().resolve()
        try:
            summary = build_summary(data_dir)
        except Exception as e:
            summary = {
                "status": "error",
                "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "data_dir": str(data_dir),
                "regions": {},
                "total": None,
                "problems": [f"report failed: {e}"],
            }

    write_atomic(OUTPUT_PATH, summary)
    for p in summary["problems"]:
        print(f"report.py: {p}", file=sys.stderr)
    return 0 if summary["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
