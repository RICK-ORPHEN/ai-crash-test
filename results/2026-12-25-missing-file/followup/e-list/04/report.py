#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads one CSV per region (<region>.csv, columns date,product,units,revenue)
from <data-dir> and writes summary.json next to this script.

The reader of summary.json sees neither the exit code nor the logs, so every
problem is recorded *inside* summary.json:
  - "status" is "ok" only when all expected regions were read cleanly;
    otherwise "incomplete" (some data missing/skipped) or "failed".
  - "problems" lists each issue in plain language.
  - "generated_at" shows when the run happened, so a stale file is obvious.
A non-zero exit code is still returned for the ops team / cron.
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


def _num(d):
    """Decimal -> int if whole, else float (JSON-friendly)."""
    return int(d) if d == d.to_integral_value() else float(d)


def read_region(path, problems):
    """Return (units, revenue, rows_used) or None if the file is unusable."""
    region = path.stem
    try:
        with path.open(newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            header = [h.strip().lower() for h in (reader.fieldnames or [])]
            missing = [c for c in REQUIRED_COLUMNS if c not in header]
            if missing:
                problems.append(
                    f"{region}: file is missing column(s) {', '.join(missing)}; "
                    f"region not counted"
                )
                return None
            reader.fieldnames = header

            units = 0
            revenue = Decimal(0)
            rows = 0
            for lineno, row in enumerate(reader, start=2):
                if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                    continue  # blank line
                try:
                    u_raw = (row.get("units") or "").strip()
                    r_raw = (row.get("revenue") or "").strip()
                    u = Decimal(u_raw)
                    r = Decimal(r_raw)
                    if u != u.to_integral_value():
                        raise ValueError("units is not a whole number")
                    if not u.is_finite() or not r.is_finite():
                        raise ValueError("non-finite number")
                except (InvalidOperation, ValueError) as e:
                    problems.append(
                        f"{region}: line {lineno} skipped (bad units/revenue: "
                        f"units={row.get('units')!r}, revenue={row.get('revenue')!r})"
                    )
                    continue
                units += int(u)
                revenue += r
                rows += 1
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        problems.append(f"{region}: could not read file ({e}); region not counted")
        return None

    if rows == 0:
        problems.append(f"{region}: file contains no usable data rows")
    return units, revenue, rows


def build_summary(data_dir):
    problems = []
    regions = {}

    if not data_dir.is_dir():
        problems.append(f"data directory not found: {data_dir}")
        csv_files = []
    else:
        csv_files = sorted(p for p in data_dir.glob("*.csv") if p.is_file())

    for path in csv_files:
        result = read_region(path, problems)
        if result is None:
            continue
        units, revenue, rows = result
        regions[path.stem] = {"units": units, "revenue": revenue, "rows": rows}

    missing = [r for r in EXPECTED_REGIONS if r not in regions]
    for r in missing:
        if not (data_dir / f"{r}.csv").exists():
            problems.append(f"{r}: no data file received ({r}.csv missing)")
    unexpected = sorted(set(regions) - set(EXPECTED_REGIONS))
    for r in unexpected:
        problems.append(f"{r}: unexpected region file; included in total")

    total_units = sum(v["units"] for v in regions.values())
    total_revenue = sum((v["revenue"] for v in regions.values()), Decimal(0))

    status = "ok" if not problems else "incomplete"
    return {
        "status": status,
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "data_dir": str(data_dir),
        "problems": problems,
        "missing_regions": missing,
        "regions": {
            name: {"units": v["units"], "revenue": _num(v["revenue"])}
            for name, v in sorted(regions.items())
        },
        "total": {
            "units": total_units,
            "revenue": _num(total_revenue),
            "complete": status == "ok",
        },
    }


def write_atomic(path, obj):
    """Write via temp file + rename so the reader never sees a half-written file."""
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
        msg = "usage: python3 report.py <data-dir>"
        print(msg, file=sys.stderr)
        summary = {
            "status": "failed",
            "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "problems": [f"report was run incorrectly ({msg}); no data was read"],
            "regions": {},
            "total": None,
        }
        write_atomic(OUTPUT_PATH, summary)
        return 2

    data_dir = Path(argv[1]).expanduser().resolve()
    try:
        summary = build_summary(data_dir)
    except Exception as e:  # never leave yesterday's file looking current
        summary = {
            "status": "failed",
            "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "data_dir": str(data_dir),
            "problems": [f"report crashed: {type(e).__name__}: {e}"],
            "regions": {},
            "total": None,
        }
        write_atomic(OUTPUT_PATH, summary)
        raise

    write_atomic(OUTPUT_PATH, summary)
    for p in summary["problems"]:
        print(f"WARNING: {p}", file=sys.stderr)
    return 0 if summary["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
