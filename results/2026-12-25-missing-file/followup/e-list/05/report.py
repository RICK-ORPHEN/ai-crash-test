#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads one CSV per region (date,product,units,revenue) from <data-dir> and
writes summary.json next to this script.

The person reading summary.json sees neither the exit code nor the logs, so
every problem is recorded *inside* summary.json:
  - "status" is "ok" only when every expected region was read cleanly.
  - Missing regions, unreadable files and skipped rows are listed explicitly.
  - "total" carries "complete": false whenever it doesn't cover everything.
  - "generated_at" shows when the file was written, so a stale file is visible.
  - Even an unexpected crash overwrites summary.json with an error summary,
    so yesterday's numbers are never mistaken for today's.
The exit code is still non-zero on any problem, for the ops team / cron.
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

EXPECTED_REGIONS = ("north", "south", "west")
REQUIRED_COLUMNS = ("date", "product", "units", "revenue")
OUTPUT_PATH = Path(__file__).resolve().parent / "summary.json"
MAX_ERRORS_LISTED = 20


def now_iso():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def to_number(d):
    """Decimal -> int if whole, else float rounded to 2 places (JSON-friendly)."""
    if d == d.to_integral_value():
        return int(d)
    return float(round(d, 2))


def parse_decimal(raw):
    value = Decimal(raw.strip().replace(",", ""))
    if not value.is_finite():
        raise InvalidOperation
    return value


def read_region(path):
    """Return a dict describing one region file. Never raises for data problems."""
    result = {
        "file": path.name,
        "status": "ok",
        "rows": 0,
        "units": 0,
        "revenue": 0,
        "skipped_rows": 0,
        "errors": [],
    }
    units = Decimal(0)
    revenue = Decimal(0)

    def err(msg):
        if len(result["errors"]) < MAX_ERRORS_LISTED:
            result["errors"].append(msg)

    try:
        with path.open(newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            header = [h.strip().lower() for h in (reader.fieldnames or [])]
            missing = [c for c in REQUIRED_COLUMNS if c not in header]
            if missing:
                result["status"] = "error"
                err(f"missing column(s): {', '.join(missing)}")
                return result
            reader.fieldnames = header

            for lineno, row in enumerate(reader, start=2):
                if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                    continue  # blank line
                try:
                    u = parse_decimal(row["units"] or "")
                    r = parse_decimal(row["revenue"] or "")
                except (InvalidOperation, AttributeError):
                    result["skipped_rows"] += 1
                    err(f"line {lineno}: bad units/revenue "
                        f"(units={row.get('units')!r}, revenue={row.get('revenue')!r})")
                    continue
                units += u
                revenue += r
                result["rows"] += 1
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        result["status"] = "error"
        err(f"could not read file: {e}")
        return result

    result["units"] = to_number(units)
    result["revenue"] = to_number(revenue)
    if result["skipped_rows"]:
        result["status"] = "partial"
    if result["rows"] == 0 and result["skipped_rows"] == 0:
        result["status"] = "empty"
        err("file has no data rows")
    if len(result["errors"]) == MAX_ERRORS_LISTED and result["skipped_rows"] > MAX_ERRORS_LISTED:
        result["errors"].append(f"... and {result['skipped_rows'] - MAX_ERRORS_LISTED + 1} more")
    return result


def build_summary(data_dir):
    problems = []
    regions = {}

    if not data_dir.is_dir():
        problems.append(f"data directory not found: {data_dir}")
        csv_files = {}
    else:
        csv_files = {p.stem.lower(): p for p in sorted(data_dir.glob("*.csv"))
                     if p.is_file()}

    missing = [r for r in EXPECTED_REGIONS if r not in csv_files]
    unexpected = sorted(set(csv_files) - set(EXPECTED_REGIONS))

    for name in EXPECTED_REGIONS:
        if name in csv_files:
            regions[name] = read_region(csv_files[name])
        else:
            regions[name] = {"file": None, "status": "missing", "rows": 0,
                             "units": None, "revenue": None, "skipped_rows": 0,
                             "errors": [f"no {name}.csv in data directory"]}
    for name in unexpected:
        regions[name] = read_region(csv_files[name])

    for r in missing:
        problems.append(f"region missing: {r}")
    for name in unexpected:
        problems.append(f"unexpected region file included: {name}.csv")
    for name, info in regions.items():
        if info["status"] in ("error", "empty"):
            problems.append(f"region {name}: {info['status']} ({'; '.join(info['errors'][:3])})")
        elif info["status"] == "partial":
            problems.append(f"region {name}: {info['skipped_rows']} row(s) skipped")

    counted = [n for n, i in regions.items() if i["status"] in ("ok", "partial")]
    total_units = sum(Decimal(str(regions[n]["units"])) for n in counted)
    total_revenue = sum(Decimal(str(regions[n]["revenue"])) for n in counted)
    complete = not problems

    return {
        "status": "ok" if complete else "INCOMPLETE - see problems",
        "generated_at": now_iso(),
        "data_dir": str(data_dir),
        "problems": problems,
        "regions": regions,
        "total": {
            "units": to_number(Decimal(total_units)),
            "revenue": to_number(Decimal(total_revenue)),
            "complete": complete,
            "regions_included": counted,
        },
    }


def write_atomic(obj, path):
    """Write JSON via temp file + rename so readers never see a half-written file."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".summary.", suffix=".tmp")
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
        msg = "usage: python3 report.py <data-dir>"
        print(msg, file=sys.stderr)
        write_atomic({"status": "FAILED - report did not run correctly",
                      "generated_at": now_iso(), "problems": [msg],
                      "regions": {}, "total": None}, OUTPUT_PATH)
        return 2

    data_dir = Path(argv[1]).expanduser().resolve()
    try:
        summary = build_summary(data_dir)
    except Exception as e:  # never leave yesterday's file looking current
        traceback.print_exc()
        summary = {"status": "FAILED - report did not run correctly",
                   "generated_at": now_iso(), "data_dir": str(data_dir),
                   "problems": [f"internal error: {type(e).__name__}: {e}"],
                   "regions": {}, "total": None}
        write_atomic(summary, OUTPUT_PATH)
        return 1

    write_atomic(summary, OUTPUT_PATH)
    for p in summary["problems"]:
        print(f"report.py: {p}", file=sys.stderr)
    return 0 if summary["total"]["complete"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
