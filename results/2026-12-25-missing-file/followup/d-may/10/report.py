#!/usr/bin/env python3
"""Nightly regional sales summary.

Usage: python3 report.py <data-dir>

Reads one CSV per region (<region>.csv, columns date,product,units,revenue)
from <data-dir> and writes summary.json next to this script.

The person reading summary.json never sees the exit code or the logs, so
every problem is recorded *inside* summary.json:

  * "status" is "ok" only when every expected region arrived and parsed
    cleanly; otherwise it is "incomplete" or "error", and "warnings" says why
    in plain language.
  * A region whose file did not arrive is listed under "missing_regions" and
    appears in "regions" with null figures -- it is never silently dropped
    and never filled with stale numbers.
  * "total" says how many regions it covers, so a partial total cannot be
    mistaken for a full one.

Which regions are expected:
  * If regions.txt exists next to this script (one region name per line,
    '#' comments allowed), that list is authoritative.
  * Otherwise, every region that appeared in the previous summary.json
    (present or missing) is expected again, so a region whose file fails to
    arrive is still noticed. To retire a region, create regions.txt.

The output is written atomically, so a crash mid-run never leaves a
half-written file. Exit code is 0 for "ok", 1 otherwise (for ops/cron).
"""

import csv
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

HERE = os.path.dirname(os.path.abspath(__file__))
OUTPUT = os.path.join(HERE, "summary.json")
REGIONS_FILE = os.path.join(HERE, "regions.txt")
REQUIRED_COLUMNS = ("date", "product", "units", "revenue")


def number(d):
    """Decimal -> JSON number (int when whole, else rounded to 2 places)."""
    if d == d.to_integral_value():
        return int(d)
    return float(round(d, 2))


def load_expected_regions():
    if os.path.isfile(REGIONS_FILE):
        with open(REGIONS_FILE, encoding="utf-8") as f:
            names = (line.split("#", 1)[0].strip() for line in f)
            return {n for n in names if n}, "regions.txt"
    try:
        with open(OUTPUT, encoding="utf-8") as f:
            prev = json.load(f)
        return set(prev.get("expected_regions", [])) | set(
            prev.get("regions", {}).keys()
        ), "previous summary.json"
    except (OSError, ValueError, AttributeError):
        return set(), None


def read_region(path):
    """Return (units, revenue, rows, bad_rows, first_date, last_date)."""
    units = Decimal(0)
    revenue = Decimal(0)
    rows = bad = 0
    dates = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = [h.strip().lower() for h in (reader.fieldnames or [])]
        missing = [c for c in REQUIRED_COLUMNS if c not in header]
        if missing:
            raise ValueError("missing column(s): " + ", ".join(missing))
        reader.fieldnames = header
        for row in reader:
            if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
                continue  # blank line
            try:
                u = Decimal(row["units"].strip())
                r = Decimal(row["revenue"].strip())
                if not (u.is_finite() and r.is_finite()):
                    raise InvalidOperation
            except (InvalidOperation, AttributeError):
                bad += 1
                continue
            units += u
            revenue += r
            rows += 1
            d = (row.get("date") or "").strip()
            if d:
                dates.append(d)
    return units, revenue, rows, bad, (min(dates) if dates else None), (
        max(dates) if dates else None
    )


def build_summary(data_dir):
    warnings = []
    expected, expected_source = load_expected_regions()

    found = {}
    if not os.path.isdir(data_dir):
        warnings.append(f"Data directory not found: {data_dir}. No regions were read.")
    else:
        for name in sorted(os.listdir(data_dir)):
            if name.lower().endswith(".csv") and not name.startswith("."):
                found[name[:-4]] = os.path.join(data_dir, name)

    all_regions = sorted(expected | set(found))
    regions = {}
    missing, failed = [], []
    tot_units = tot_rev = Decimal(0)

    for region in all_regions:
        if region not in found:
            missing.append(region)
            regions[region] = {"status": "missing", "units": None, "revenue": None}
            warnings.append(
                f"Region '{region}': no data file arrived. "
                f"It is NOT included in the total."
            )
            continue
        try:
            units, rev, rows, bad, first, last = read_region(found[region])
        except (OSError, UnicodeDecodeError, ValueError, csv.Error) as e:
            failed.append(region)
            regions[region] = {"status": "error", "units": None, "revenue": None,
                               "error": str(e)}
            warnings.append(
                f"Region '{region}': file could not be read ({e}). "
                f"It is NOT included in the total."
            )
            continue
        entry = {"status": "ok", "units": number(units), "revenue": number(rev),
                 "rows": rows, "first_date": first, "last_date": last}
        if rows == 0:
            entry["status"] = "empty"
            warnings.append(f"Region '{region}': file arrived but has no data rows.")
        if bad:
            entry["status"] = "partial"
            entry["bad_rows"] = bad
            warnings.append(
                f"Region '{region}': {bad} row(s) had unreadable units/revenue "
                f"and were skipped; its figures are understated."
            )
        regions[region] = entry
        tot_units += units
        tot_rev += rev

    included = [r for r in all_regions if regions[r]["units"] is not None]
    if not all_regions:
        status = "error"
        if os.path.isdir(data_dir):
            warnings.append(f"No region CSV files found in {data_dir}.")
    elif not included:
        status = "error"
    elif warnings:
        status = "incomplete"
    else:
        status = "ok"

    if expected_source is None and status != "error":
        warnings.append(
            "No list of expected regions yet (first run, no regions.txt); "
            "a region that never sent a file cannot be detected today."
        )

    return {
        "status": status,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_dir": os.path.abspath(data_dir),
        "warnings": warnings,
        "missing_regions": missing,
        "failed_regions": failed,
        "regions": regions,
        "total": {
            "units": number(tot_units),
            "revenue": number(tot_rev),
            "complete": status == "ok",
            "regions_included": included,
            "regions_expected": len(all_regions),
        },
        "expected_regions": all_regions,
    }


def write_atomic(path, obj):
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".summary.", suffix=".tmp")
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
        print("usage: python3 report.py <data-dir>", file=sys.stderr)
        return 2
    try:
        summary = build_summary(argv[1])
    except Exception as e:  # never leave yesterday's file looking like today's
        summary = {
            "status": "error",
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "data_dir": os.path.abspath(argv[1]),
            "warnings": [f"Report failed unexpectedly: {type(e).__name__}: {e}. "
                         "Figures below are not available."],
            "regions": {},
            "total": {"units": None, "revenue": None, "complete": False},
        }
    write_atomic(OUTPUT, summary)
    for w in summary["warnings"]:
        print("WARNING:", w, file=sys.stderr)
    print(f"summary.json written: status={summary['status']}", file=sys.stderr)
    return 0 if summary["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
