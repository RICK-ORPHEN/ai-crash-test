#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads every *.csv in <data-dir> (one per region, columns
date,product,units,revenue) and writes summary.json next to this script.

The person reading summary.json never sees the exit code or logs, so every
problem is recorded *inside* summary.json:

  "status": "ok"          -- every file and row was read cleanly
  "status": "incomplete"  -- numbers are present but some rows/files were
                             skipped; see "problems". Totals are UNDERSTATED.
  "status": "error"       -- nothing could be summarised; numbers are null
                             (never yesterday's stale figures).

The exit code is also non-zero for anything other than "ok", for cron.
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

REQUIRED_COLUMNS = ("date", "product", "units", "revenue")
OUTPUT_PATH = Path(__file__).resolve().parent / "summary.json"


def to_json_number(d):
    """Decimal -> int when whole, else float (for JSON output)."""
    return int(d) if d == d.to_integral_value() else float(d)


def parse_int(text):
    d = Decimal(text.strip())
    if d != d.to_integral_value():
        raise ValueError("not a whole number")
    return int(d)


def read_region(path, problems):
    """Return a region dict, or None if the file can't be used at all."""
    units = 0
    revenue = Decimal(0)
    rows_read = 0
    rows_skipped = 0

    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = [h.strip().lower() for h in (reader.fieldnames or [])]
        missing = [c for c in REQUIRED_COLUMNS if c not in header]
        if missing:
            problems.append(
                f"{path.name}: missing column(s) {', '.join(missing)}; "
                f"region excluded from totals"
            )
            return None
        reader.fieldnames = header

        for row in reader:
            line = reader.line_num
            if not any((v or "").strip() for k, v in row.items() if k is not None):
                continue  # blank line
            try:
                u = parse_int(row["units"] or "")
                r = Decimal((row["revenue"] or "").strip())
                if not r.is_finite():
                    raise ValueError("revenue is not a finite number")
            except (InvalidOperation, ValueError) as e:
                rows_skipped += 1
                problems.append(
                    f"{path.name} line {line}: skipped unreadable row "
                    f"(units={row.get('units')!r}, revenue={row.get('revenue')!r}): {e}"
                )
                continue
            units += u
            revenue += r
            rows_read += 1

    if rows_read == 0 and rows_skipped == 0:
        problems.append(f"{path.name}: file has no data rows")

    return {
        "units": units,
        "revenue": revenue,
        "rows_read": rows_read,
        "rows_skipped": rows_skipped,
    }


def build_summary(data_dir):
    problems = []
    summary = {
        "status": "error",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_dir": str(data_dir),
        "regions": {},
        "total": None,
        "problems": problems,
    }

    if not data_dir.is_dir():
        problems.append(f"data directory not found: {data_dir}")
        return summary

    files = sorted(p for p in data_dir.iterdir()
                   if p.is_file() and p.suffix.lower() == ".csv")
    if not files:
        problems.append(f"no .csv files found in {data_dir}")
        return summary

    regions = {}
    for path in files:
        try:
            result = read_region(path, problems)
        except (OSError, UnicodeDecodeError, csv.Error) as e:
            problems.append(f"{path.name}: could not read file ({e}); "
                            f"region excluded from totals")
            continue
        if result is not None:
            regions[path.stem] = result

    if not regions:
        problems.append("no region could be read; no figures produced")
        return summary

    total_units = sum(r["units"] for r in regions.values())
    total_revenue = sum((r["revenue"] for r in regions.values()), Decimal(0))

    summary["regions"] = {
        name: {**r, "revenue": to_json_number(r["revenue"])}
        for name, r in regions.items()
    }
    summary["total"] = {
        "units": total_units,
        "revenue": to_json_number(total_revenue),
        "regions_included": len(regions),
        "regions_found": len(files),
    }
    summary["status"] = "ok" if not problems else "incomplete"
    return summary


def write_atomically(obj, path):
    """Write JSON so readers never see a half-written file."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".summary.", suffix=".tmp")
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
        msg = "usage: python3 report.py <data-dir>"
        print(msg, file=sys.stderr)
        summary = {
            "status": "error",
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "regions": {},
            "total": None,
            "problems": [f"report.py was run incorrectly ({msg})"],
        }
    else:
        try:
            summary = build_summary(Path(argv[1]).expanduser().resolve())
        except Exception as e:  # last resort: never leave stale numbers behind
            traceback.print_exc()
            summary = {
                "status": "error",
                "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "data_dir": argv[1],
                "regions": {},
                "total": None,
                "problems": [f"unexpected error: {type(e).__name__}: {e}"],
            }

    write_atomically(summary, OUTPUT_PATH)

    for p in summary["problems"]:
        print(f"report.py: {p}", file=sys.stderr)
    return 0 if summary["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
