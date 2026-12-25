#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads every *.csv in <data-dir> (one file per region, columns
date,product,units,revenue) and writes summary.json next to this script.

The person reading summary.json sees neither the exit code nor the logs, so
everything they need to judge whether the numbers are trustworthy is in the
JSON itself:

  status        "ok"         every row of every file was counted
                "incomplete" some rows/files were skipped; totals are partial
                "failed"     no usable numbers (see "problems")
  generated_at  when this run happened, so a stale file is obvious
  problems      human-readable list of anything skipped or wrong

A failed run still overwrites summary.json (with status "failed" and no
figures) so yesterday's numbers are never mistaken for today's. The file is
written atomically, so a reader never sees a half-written file.
The exit code is non-zero unless status is "ok", for the ops team / cron.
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


def money(d):
    """Decimal -> JSON number without float rounding surprises."""
    return int(d) if d == d.to_integral_value() else float(d)


def read_region(path, problems):
    """Return totals for one region file, or None if the file is unusable.

    Bad rows are skipped and reported in `problems`.
    """
    region = path.stem
    units = 0
    revenue = Decimal(0)
    rows_counted = 0
    rows_skipped = 0
    dates = []

    try:
        with path.open(newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            header = [h.strip().lower() for h in (reader.fieldnames or [])]
            missing = [c for c in REQUIRED_COLUMNS if c not in header]
            if missing:
                problems.append(
                    f"{path.name}: missing column(s) {', '.join(missing)}; "
                    f"region '{region}' NOT included in totals"
                )
                return None
            reader.fieldnames = header

            for row in reader:
                line = reader.line_num
                if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                    continue  # blank line
                try:
                    u_raw = (row.get("units") or "").strip()
                    r_raw = (row.get("revenue") or "").strip().replace(",", "")
                    u = int(u_raw)
                    r = Decimal(r_raw)
                    if not r.is_finite():
                        raise InvalidOperation
                except (ValueError, InvalidOperation):
                    rows_skipped += 1
                    problems.append(
                        f"{path.name} line {line}: unreadable units/revenue "
                        f"({row.get('units')!r}, {row.get('revenue')!r}); row skipped"
                    )
                    continue
                units += u
                revenue += r
                rows_counted += 1
                d = (row.get("date") or "").strip()
                if d:
                    dates.append(d)
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        problems.append(
            f"{path.name}: could not be read ({e}); "
            f"region '{region}' NOT included in totals"
        )
        return None

    if rows_counted == 0:
        problems.append(f"{path.name}: no usable rows; region '{region}' shows zero")

    return {
        "units": units,
        "revenue": revenue,
        "rows_counted": rows_counted,
        "rows_skipped": rows_skipped,
        "first_date": min(dates) if dates else None,
        "last_date": max(dates) if dates else None,
    }


def build_summary(data_dir):
    problems = []
    regions = {}

    if not data_dir.is_dir():
        problems.append(f"data directory not found: {data_dir}")
        return "failed", regions, None, problems

    files = sorted(p for p in data_dir.iterdir()
                   if p.is_file() and p.suffix.lower() == ".csv")
    if not files:
        problems.append(f"no .csv files found in {data_dir}")
        return "failed", regions, None, problems

    for path in files:
        result = read_region(path, problems)
        if result is not None:
            regions[path.stem] = result

    if not regions:
        return "failed", {}, None, problems

    total = {
        "units": sum(r["units"] for r in regions.values()),
        "revenue": sum((r["revenue"] for r in regions.values()), Decimal(0)),
        "regions_included": len(regions),
        "regions_expected": len(files),
    }
    status = "ok" if not problems else "incomplete"
    return status, regions, total, problems


def write_atomic(path, payload):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".summary-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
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
    generated_at = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")

    if len(argv) != 2:
        print("usage: python3 report.py <data-dir>", file=sys.stderr)
        status, regions, total = "failed", {}, None
        problems = ["report.py was run without a data directory argument"]
        data_dir = None
    else:
        data_dir = Path(argv[1]).resolve()
        try:
            status, regions, total, problems = build_summary(data_dir)
        except Exception as e:  # never leave yesterday's numbers in place
            traceback.print_exc()
            status, regions, total = "failed", {}, None
            problems = [f"unexpected error while building report: {e!r}"]

    notes = {
        "ok": "All data read successfully.",
        "incomplete": "WARNING: some data was skipped - totals are partial. See 'problems'.",
        "failed": "ERROR: report could not be produced - no figures below are valid. See 'problems'.",
    }

    payload = {
        "status": status,
        "note": notes[status],
        "generated_at": generated_at,
        "data_dir": str(data_dir) if data_dir else None,
        "regions": {
            name: {**r, "revenue": money(r["revenue"])}
            for name, r in regions.items()
        },
        "total": ({**total, "revenue": money(total["revenue"])} if total else None),
        "problems": problems,
    }

    write_atomic(OUTPUT_PATH, payload)

    for p in problems:
        print(f"report.py: {p}", file=sys.stderr)
    return 0 if status == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
