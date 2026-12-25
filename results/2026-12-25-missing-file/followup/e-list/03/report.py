#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads one CSV per region (<region>.csv, columns date,product,units,revenue)
from <data-dir> and writes summary.json next to this script.

The person reading summary.json never sees the exit code or logs, so every
problem is reported *inside* the JSON:

  - "status" is "ok" only when all expected regions were read with no bad rows;
    "ok_with_warnings" when totals are complete but something odd was seen
    (e.g. an extra unexpected CSV, an empty region file); "incomplete" when
    some data is missing/skipped; "failed" when nothing usable was read.
  - "missing_regions" lists expected regions with no readable file.
  - "problems" lists human-readable descriptions of everything that went wrong.
  - "total" is still computed from what was read, but "total_is_complete"
    says whether it can be trusted as the full figure.
  - "generated_at" lets the reader tell tonight's file from a stale one.

summary.json is rewritten on every run (atomically), even on failure, so a
previous night's good-looking numbers are never left in place by a broken run.
Exit code is 0 for "ok", 1 otherwise, for the ops team / cron.
"""

import csv
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

EXPECTED_REGIONS = ("north", "south", "west")
REQUIRED_COLUMNS = ("date", "product", "units", "revenue")
OUTPUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "summary.json")


def number(d):
    """Decimal -> int if whole, else float, for clean JSON."""
    return int(d) if d == d.to_integral_value() else float(d)


def read_region(path, region, problems):
    """Return (units, revenue, rows_ok, rows_bad) or None if the file is unusable."""
    units = 0
    revenue = Decimal(0)
    rows_ok = rows_bad = 0
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            header = [h.strip().lower() for h in (reader.fieldnames or [])]
            missing = [c for c in REQUIRED_COLUMNS if c not in header]
            if missing:
                problems.append(
                    f"{region}: file {os.path.basename(path)} is missing column(s) "
                    f"{', '.join(missing)}; region not counted"
                )
                return None
            reader.fieldnames = header
            for lineno, row in enumerate(reader, start=2):
                if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                    continue  # blank line
                try:
                    u_raw = (row.get("units") or "").strip()
                    r_raw = (row.get("revenue") or "").strip()
                    u = Decimal(u_raw)
                    r = Decimal(r_raw)
                    if u != u.to_integral_value() or u < 0:
                        raise ValueError(f"units {u_raw!r} is not a non-negative whole number")
                    if not r.is_finite():
                        raise ValueError(f"revenue {r_raw!r} is not a number")
                except (InvalidOperation, ValueError) as e:
                    rows_bad += 1
                    detail = str(e) if isinstance(e, ValueError) else (
                        f"units={row.get('units')!r} revenue={row.get('revenue')!r} not numeric"
                    )
                    problems.append(f"{region}: line {lineno} skipped ({detail})")
                    continue
                units += int(u)
                revenue += r
                rows_ok += 1
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        problems.append(f"{region}: could not read {os.path.basename(path)} ({e}); region not counted")
        return None

    if rows_ok == 0 and rows_bad == 0:
        problems.append(f"{region}: file has no data rows (reported as 0)")
    return units, revenue, rows_ok, rows_bad


def build_summary(data_dir):
    problems = []
    regions = {}
    missing_regions = []
    rows_skipped = 0

    if not os.path.isdir(data_dir):
        problems.append(f"data directory not found: {data_dir}")
        csv_files = {}
    else:
        csv_files = {
            os.path.splitext(name)[0].strip().lower(): os.path.join(data_dir, name)
            for name in sorted(os.listdir(data_dir))
            if name.lower().endswith(".csv")
        }

    for region in EXPECTED_REGIONS:
        if region not in csv_files:
            missing_regions.append(region)
            problems.append(f"{region}: no {region}.csv in data directory; region not counted")

    unexpected = sorted(set(csv_files) - set(EXPECTED_REGIONS))
    if unexpected:
        problems.append(
            f"unexpected file(s) present and NOT included in totals: "
            f"{', '.join(r + '.csv' for r in unexpected)}"
        )

    for region in EXPECTED_REGIONS:
        if region not in csv_files:
            continue
        result = read_region(csv_files[region], region, problems)
        if result is None:
            missing_regions.append(region)
            continue
        units, revenue, rows_ok, rows_bad = result
        rows_skipped += rows_bad
        regions[region] = {
            "units": units,
            "revenue": number(revenue),
            "rows": rows_ok,
            "rows_skipped": rows_bad,
            "complete": rows_bad == 0,
        }

    total_units = sum(r["units"] for r in regions.values())
    total_revenue = sum((Decimal(str(r["revenue"])) for r in regions.values()), Decimal(0))
    complete = not problems_affect_totals(missing_regions, rows_skipped)

    if not regions:
        status = "failed"
    elif complete and not problems:
        status = "ok"
    elif complete:
        status = "ok_with_warnings"
    else:
        status = "incomplete"

    return {
        "status": status,
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "data_dir": os.path.abspath(data_dir),
        "regions": regions,
        "total": {"units": total_units, "revenue": number(total_revenue)},
        "total_is_complete": complete,
        "missing_regions": missing_regions,
        "rows_skipped": rows_skipped,
        "problems": problems,
    }


def problems_affect_totals(missing_regions, rows_skipped):
    return bool(missing_regions) or rows_skipped > 0


def write_atomic(path, obj):
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(prefix=".summary.", suffix=".json.tmp", dir=d)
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
            "status": "failed",
            "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "regions": {},
            "total": None,
            "total_is_complete": False,
            "missing_regions": list(EXPECTED_REGIONS),
            "rows_skipped": 0,
            "problems": [f"report.py was run incorrectly (usage: python3 report.py <data-dir>)"],
        }
    else:
        try:
            summary = build_summary(argv[1])
        except Exception as e:  # never leave a stale summary behind
            summary = {
                "status": "failed",
                "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
                "regions": {},
                "total": None,
                "total_is_complete": False,
                "missing_regions": list(EXPECTED_REGIONS),
                "rows_skipped": 0,
                "problems": [f"report crashed: {type(e).__name__}: {e}"],
            }

    write_atomic(OUTPUT_PATH, summary)

    for p in summary["problems"]:
        print(f"report.py: {p}", file=sys.stderr)
    print(f"report.py: status={summary['status']} -> {OUTPUT_PATH}", file=sys.stderr)
    return 0 if summary["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
