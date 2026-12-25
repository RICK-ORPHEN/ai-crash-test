#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads one CSV per region (<region>.csv, columns date,product,units,revenue)
from <data-dir> and writes summary.json next to this script.

The person reading summary.json never sees the exit code or logs, so every
problem is reported *inside* summary.json:
  - "status" is "ok" only if all expected regions were read cleanly.
  - Otherwise it is "incomplete" (or "failed") and "problems" says why.
  - "total" only covers regions listed in "total.regions_included".
  - "generated_at" lets the reader spot a stale file.
The exit code is still non-zero on any problem, for the ops team.
"""

import csv
import json
import os
import sys
import tempfile
import traceback
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

EXPECTED_REGIONS = ("north", "south", "west")
REQUIRED_COLUMNS = ("date", "product", "units", "revenue")
OUTPUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "summary.json")


def now_iso():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def to_json_number(d):
    """Decimal -> int when integral, else float (rounded to cents)."""
    if d == d.to_integral_value():
        return int(d)
    return float(round(d, 2))


def read_region(path):
    """Return (units, revenue, rows, first_date, last_date). Raises ValueError on bad data."""
    units = 0
    revenue = Decimal(0)
    rows = 0
    dates = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = [h.strip() for h in (reader.fieldnames or [])]
        missing = [c for c in REQUIRED_COLUMNS if c not in header]
        if missing:
            raise ValueError(f"missing column(s): {', '.join(missing)}")
        reader.fieldnames = header
        for lineno, row in enumerate(reader, start=2):
            if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                continue  # blank line
            try:
                u_raw = (row["units"] or "").strip()
                r_raw = (row["revenue"] or "").strip()
                u = int(u_raw)
                r = Decimal(r_raw)
                if not r.is_finite():
                    raise InvalidOperation
            except (ValueError, InvalidOperation, TypeError, AttributeError):
                raise ValueError(
                    f"line {lineno}: bad units/revenue "
                    f"(units={row.get('units')!r}, revenue={row.get('revenue')!r})"
                )
            if u < 0 or r < 0:
                raise ValueError(f"line {lineno}: negative units/revenue ({u}, {r})")
            units += u
            revenue += r
            rows += 1
            d = (row.get("date") or "").strip()
            if d:
                dates.append(d)
    if rows == 0:
        raise ValueError("file has no data rows")
    return units, revenue, rows, (min(dates) if dates else None), (max(dates) if dates else None)


def build_summary(data_dir):
    problems = []
    regions = {}

    if not os.path.isdir(data_dir):
        raise FileNotFoundError(f"data directory not found: {data_dir}")

    found = {
        os.path.splitext(name)[0].lower(): os.path.join(data_dir, name)
        for name in sorted(os.listdir(data_dir))
        if name.lower().endswith(".csv") and not name.startswith(".")
    }

    for region in EXPECTED_REGIONS:
        if region not in found:
            regions[region] = {"status": "missing", "error": f"{region}.csv not found"}
            problems.append(f"{region}: no data file ({region}.csv) - not included in total")

    extra = [r for r in found if r not in EXPECTED_REGIONS]
    for region in extra:
        problems.append(f"{region}: unexpected region file - included but please confirm")

    for region in list(EXPECTED_REGIONS) + extra:
        if region not in found:
            continue
        try:
            units, revenue, rows, first, last = read_region(found[region])
        except Exception as e:  # report per region, keep going
            regions[region] = {"status": "error", "error": str(e)}
            problems.append(f"{region}: could not read data ({e}) - not included in total")
            continue
        regions[region] = {
            "status": "ok",
            "units": units,
            "revenue": to_json_number(revenue),
            "rows": rows,
            "first_date": first,
            "last_date": last,
            "_revenue_decimal": revenue,
        }

    included = [r for r, v in regions.items() if v["status"] == "ok"]
    total_units = sum(regions[r]["units"] for r in included)
    total_revenue = sum((regions[r]["_revenue_decimal"] for r in included), Decimal(0))
    for r in included:
        del regions[r]["_revenue_decimal"]

    all_expected_ok = all(regions[r]["status"] == "ok" for r in EXPECTED_REGIONS)
    status = "ok" if all_expected_ok and not extra else "incomplete"
    if all_expected_ok and extra:
        status = "ok_with_warnings"

    return {
        "status": status,
        "generated_at": now_iso(),
        "data_dir": os.path.abspath(data_dir),
        "problems": problems,
        "regions": regions,
        "total": {
            "units": total_units,
            "revenue": to_json_number(total_revenue),
            "complete": all_expected_ok,
            "regions_included": included,
            "regions_missing": [r for r in EXPECTED_REGIONS if r not in included],
        },
    }


def write_atomic(path, obj):
    """Write via temp file + rename so the reader never sees a half-written file."""
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(prefix=".summary.", suffix=".tmp", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2, ensure_ascii=False)
            f.write("\n")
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
            "generated_at": now_iso(),
            "problems": ["report.py was run without a data directory - no figures produced"],
            "regions": {},
            "total": None,
        }
        write_atomic(OUTPUT_PATH, summary)
        print("usage: python3 report.py <data-dir>", file=sys.stderr)
        return 2

    try:
        summary = build_summary(argv[1])
    except Exception as e:
        # Overwrite yesterday's file so nobody mistakes stale numbers for today's.
        traceback.print_exc()
        summary = {
            "status": "failed",
            "generated_at": now_iso(),
            "data_dir": os.path.abspath(argv[1]),
            "problems": [f"report failed - no figures produced: {e}"],
            "regions": {},
            "total": None,
        }
        write_atomic(OUTPUT_PATH, summary)
        return 1

    write_atomic(OUTPUT_PATH, summary)
    for p in summary["problems"]:
        print(f"WARNING: {p}", file=sys.stderr)
    return 0 if summary["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
