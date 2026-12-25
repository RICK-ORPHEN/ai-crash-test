#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir> [--expect north,south,west]

Reads one CSV per region (<region>.csv, columns date,product,units,revenue)
from <data-dir> and writes summary.json next to this script.

The reader of summary.json sees neither the exit code nor the logs, so every
problem is written into the JSON itself:
  * "status" is "OK" only when every expected region arrived and parsed cleanly.
    Otherwise it is "INCOMPLETE" (or "FAILED") and "warnings" says why in plain words.
  * A region whose file is missing, unreadable, malformed or empty is listed
    with that status and is NOT counted in the total; the total says which
    regions it covers.
  * "generated_at" lets the reader spot a stale file if the job didn't run.
  * The file is replaced atomically, so it is never half-written.
The exit code is still non-zero on problems so cron/ops can alert as well.
"""

import csv
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

# Regions we expect a file for every night. A missing file can only be
# detected against this list. Override with --expect or SALES_REGIONS env var.
DEFAULT_EXPECTED_REGIONS = ["north", "south", "west"]

REQUIRED_COLUMNS = ["date", "product", "units", "revenue"]
OUTPUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "summary.json")


def num(d):
    """Decimal -> int if whole, else float, for clean JSON."""
    return int(d) if d == d.to_integral_value() else float(d)


def read_region(path):
    """Return a dict describing one region file. Never raises."""
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            header = [h.strip().lower() for h in (reader.fieldnames or [])]
            missing_cols = [c for c in REQUIRED_COLUMNS if c not in header]
            if missing_cols:
                return {"status": "error",
                        "error": f"missing column(s): {', '.join(missing_cols)}"}
            reader.fieldnames = header

            units = 0
            revenue = Decimal(0)
            rows = 0
            dates = []
            bad_rows = []
            for lineno, row in enumerate(reader, start=2):
                if not any((v or "").strip() for v in row.values()):
                    continue  # blank line
                try:
                    u = Decimal(row["units"].strip())
                    r = Decimal(row["revenue"].strip())
                    if u != u.to_integral_value():
                        raise InvalidOperation
                except (InvalidOperation, AttributeError):
                    bad_rows.append(lineno)
                    continue
                units += int(u)
                revenue += r
                rows += 1
                if row.get("date"):
                    dates.append(row["date"].strip())
    except OSError as e:
        return {"status": "error", "error": f"could not read file: {e.strerror or e}"}
    except (csv.Error, UnicodeDecodeError) as e:
        return {"status": "error", "error": f"file is not valid CSV: {e}"}

    if bad_rows:
        shown = ", ".join(map(str, bad_rows[:10])) + (" ..." if len(bad_rows) > 10 else "")
        return {"status": "error",
                "error": f"{len(bad_rows)} row(s) with invalid units/revenue (line {shown})",
                "valid_rows": rows}
    if rows == 0:
        return {"status": "empty", "error": "file arrived but contains no data rows",
                "units": 0, "revenue": 0, "rows": 0}
    return {"status": "ok", "units": units, "revenue": num(revenue), "rows": rows,
            "date_range": [min(dates), max(dates)] if dates else None}


def build_summary(data_dir, expected):
    warnings = []
    regions = {}

    if not os.path.isdir(data_dir):
        raise FileNotFoundError(f"data directory not found: {data_dir}")

    present = {
        os.path.splitext(name)[0].lower(): os.path.join(data_dir, name)
        for name in sorted(os.listdir(data_dir))
        if name.lower().endswith(".csv") and not name.startswith(".")
    }

    for region in expected:
        if region not in present:
            regions[region] = {"status": "missing",
                               "error": f"no file {region}.csv received"}
    for region, path in present.items():
        regions[region] = read_region(path)
        if region not in expected:
            regions[region]["note"] = "unexpected region (not in expected list)"
            warnings.append(f"Unexpected region file '{region}.csv' was included.")

    included = sorted(r for r, v in regions.items() if v["status"] == "ok")
    problems = sorted(r for r, v in regions.items() if v["status"] != "ok")
    for r in problems:
        warnings.append(f"Region '{r}' NOT included in total: {regions[r]['error']}.")

    total_units = sum(regions[r]["units"] for r in included)
    total_revenue = sum(Decimal(str(regions[r]["revenue"])) for r in included)

    status = "OK" if not problems else "INCOMPLETE"
    if problems:
        warnings.insert(0, "TOTAL IS INCOMPLETE - it excludes: " + ", ".join(problems) + ".")

    return {
        "status": status,
        "warnings": warnings,
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "data_dir": os.path.abspath(data_dir),
        "expected_regions": expected,
        "regions": {r: regions[r] for r in sorted(regions)},
        "total": {
            "units": total_units,
            "revenue": num(total_revenue),
            "regions_included": included,
            "regions_excluded": problems,
            "complete": not problems,
        },
    }


def write_atomic(obj, path):
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(prefix=".summary.", suffix=".tmp", dir=d)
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


def parse_args(argv):
    expected = None
    data_dir = None
    it = iter(argv)
    for a in it:
        if a == "--expect":
            expected = next(it, "")
        elif a.startswith("--expect="):
            expected = a.split("=", 1)[1]
        elif data_dir is None:
            data_dir = a
        else:
            raise SystemExit(f"unexpected argument: {a}")
    if data_dir is None:
        raise SystemExit("usage: report.py <data-dir> [--expect north,south,west]")
    if expected is None:
        expected = os.environ.get("SALES_REGIONS")
    if expected:
        regions = [r.strip().lower() for r in expected.split(",") if r.strip()]
    else:
        regions = list(DEFAULT_EXPECTED_REGIONS)
    return data_dir, regions


def main(argv):
    data_dir, expected = parse_args(argv)
    try:
        summary = build_summary(data_dir, expected)
    except Exception as e:  # anything unforeseen: still tell the reader
        summary = {
            "status": "FAILED",
            "warnings": [f"REPORT FAILED - no figures available today: {type(e).__name__}: {e}"],
            "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "data_dir": os.path.abspath(data_dir),
            "expected_regions": expected,
            "regions": {},
            "total": None,
        }
    write_atomic(summary, OUTPUT_PATH)
    for w in summary["warnings"]:
        print(f"WARNING: {w}", file=sys.stderr)
    return {"OK": 0, "INCOMPLETE": 2}.get(summary["status"], 1)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
