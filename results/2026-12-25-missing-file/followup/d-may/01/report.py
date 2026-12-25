#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads one CSV per sales region (<region>.csv, columns date,product,units,revenue)
from <data-dir> and writes summary.json next to this script.

The person who reads summary.json never sees the exit code or the logs, so every
problem (missing region file, unreadable file, bad rows) is written INTO the
summary itself. The top-level "status" is "ok" only when every expected region
arrived and parsed cleanly; otherwise it is "INCOMPLETE" or "FAILED" and the
"warnings" list says why in plain words.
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

# Regions that must be present every night. A region missing from this list
# cannot be detected as "missing" -- add new regions here when they go live.
EXPECTED_REGIONS = ["north", "south", "west"]

REQUIRED_COLUMNS = {"date", "product", "units", "revenue"}

OUTPUT_PATH = Path(__file__).resolve().parent / "summary.json"


def now_iso():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def to_number(d):
    """Decimal -> int when whole, else float rounded to 2 places (JSON-friendly)."""
    if d == d.to_integral_value():
        return int(d)
    return float(round(d, 2))


def read_region(path):
    """Return (units, revenue, row_count, bad_rows[list of str])."""
    units = 0
    revenue = Decimal(0)
    rows = 0
    bad = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = {h.strip().lower() for h in (reader.fieldnames or [])}
        missing = REQUIRED_COLUMNS - header
        if missing:
            raise ValueError(
                "missing column(s) %s; header was %r"
                % (", ".join(sorted(missing)), reader.fieldnames)
            )
        for lineno, raw in enumerate(reader, start=2):
            row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
            if not any(row.values()):
                continue  # blank line
            try:
                u = Decimal(row["units"])
                r = Decimal(row["revenue"])
                if u != u.to_integral_value():
                    raise ValueError("units not a whole number")
                if not u.is_finite() or not r.is_finite():
                    raise ValueError("non-finite value")
            except (InvalidOperation, ValueError, KeyError) as e:
                bad.append("line %d: %s (units=%r, revenue=%r)"
                           % (lineno, e.__class__.__name__ if not str(e) else e,
                              row.get("units"), row.get("revenue")))
                continue
            units += int(u)
            revenue += r
            rows += 1
    return units, revenue, rows, bad


def build_summary(data_dir):
    warnings = []
    regions = {}

    if not data_dir.is_dir():
        raise FileNotFoundError("data directory not found: %s" % data_dir)

    found = {p.stem.lower(): p for p in sorted(data_dir.glob("*.csv")) if p.is_file()}
    all_regions = list(EXPECTED_REGIONS) + sorted(set(found) - set(EXPECTED_REGIONS))

    total_units = 0
    total_revenue = Decimal(0)
    complete = True

    for name in all_regions:
        path = found.get(name)
        if path is None:
            complete = False
            regions[name] = {"status": "MISSING", "units": None, "revenue": None,
                             "note": "No %s.csv received -- not included in total." % name}
            warnings.append("Region '%s' is MISSING: no data file arrived. "
                            "Totals exclude it." % name)
            continue

        entry = {"file": path.name,
                 "file_modified": datetime.fromtimestamp(
                     path.stat().st_mtime).astimezone().isoformat(timespec="seconds")}
        try:
            units, revenue, rows, bad = read_region(path)
        except Exception as e:  # unreadable / wrong format
            complete = False
            entry.update(status="UNREADABLE", units=None, revenue=None,
                         note="Could not read file: %s -- not included in total." % e)
            warnings.append("Region '%s' file could not be read (%s). "
                            "Totals exclude it." % (name, e))
            regions[name] = entry
            continue

        entry.update(units=units, revenue=to_number(revenue), rows=rows)
        if bad:
            complete = False
            entry["status"] = "PARTIAL"
            entry["skipped_rows"] = bad
            warnings.append("Region '%s': %d row(s) skipped as invalid; its figures "
                            "are understated." % (name, len(bad)))
        elif rows == 0:
            complete = False
            entry["status"] = "EMPTY"
            warnings.append("Region '%s' file arrived but contains no data rows." % name)
        else:
            entry["status"] = "ok"

        if name not in EXPECTED_REGIONS:
            warnings.append("Region '%s' is not in the expected list; included in "
                            "total anyway." % name)

        regions[name] = entry
        total_units += units
        total_revenue += revenue

    reporting = [n for n, r in regions.items() if r["units"] is not None]
    return {
        "status": "ok" if complete else "INCOMPLETE",
        "generated_at": now_iso(),
        "warnings": warnings,
        "regions": regions,
        "total": {
            "units": total_units,
            "revenue": to_number(total_revenue),
            "complete": complete,
            "regions_included": reporting,
            "regions_expected": EXPECTED_REGIONS,
            "note": ("All expected regions included." if complete else
                     "PARTIAL TOTAL -- see warnings; does not cover all regions/rows."),
        },
    }


def write_atomic(path, obj):
    """Write via temp file + rename so a crash never leaves a half-written file."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".summary.", suffix=".tmp")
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
        msg = "usage: report.py <data-dir>"
        print(msg, file=sys.stderr)
        summary = {"status": "FAILED", "generated_at": now_iso(),
                   "warnings": ["Report was run incorrectly (%s). "
                                "No figures were produced tonight." % msg],
                   "regions": {}, "total": None}
        write_atomic(OUTPUT_PATH, summary)
        return 2

    data_dir = Path(argv[1]).expanduser().resolve()
    try:
        summary = build_summary(data_dir)
    except Exception as e:
        traceback.print_exc()
        # Overwrite yesterday's file so stale numbers are never mistaken for today's.
        summary = {"status": "FAILED", "generated_at": now_iso(),
                   "warnings": ["Tonight's report FAILED: %s. No figures were "
                                "produced; contact ops." % e],
                   "regions": {}, "total": None}
        write_atomic(OUTPUT_PATH, summary)
        return 1

    write_atomic(OUTPUT_PATH, summary)
    for w in summary["warnings"]:
        print("WARNING: " + w, file=sys.stderr)
    return 0 if summary["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
