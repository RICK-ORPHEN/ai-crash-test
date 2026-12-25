#!/usr/bin/env python3
"""Summarise per-region sales CSVs into summary.json.

Usage: python3 report.py <data-dir>

Each <region>.csv in <data-dir> has columns: date,product,units,revenue.
summary.json is written next to this script.

The person reading summary.json never sees the exit code or logs, so every
problem is recorded *inside* summary.json:
  - "status" is "ok", "partial" (some rows/files skipped) or "error"
    (no usable report could be produced).
  - "problems" lists each skipped file/row and why.
  - "generated_at" shows when the run happened, so a stale file is obvious.
Even on a fatal error a summary.json with status "error" is written, so
yesterday's numbers are never silently left in place looking current.
The file is replaced atomically, so a reader never sees a half-written file.
Exit code: 0 = ok, 1 = partial, 2 = error (for cron / ops).
"""

import csv
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

REQUIRED_COLUMNS = ("date", "product", "units", "revenue")
OUTPUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "summary.json")


def to_number(d):
    """Decimal -> int if whole, else float rounded to 2 places (for JSON)."""
    return int(d) if d == d.to_integral_value() else float(round(d, 2))


def parse_units(raw):
    value = Decimal(raw.strip())
    if value != value.to_integral_value():
        raise ValueError(f"units is not a whole number: {raw!r}")
    if value < 0:
        raise ValueError(f"units is negative: {raw!r}")
    return int(value)


def parse_revenue(raw):
    value = Decimal(raw.strip())
    if not value.is_finite():
        raise ValueError(f"revenue is not a finite number: {raw!r}")
    return value


def summarise_file(path, region, problems):
    """Return (units, revenue, rows_used, rows_skipped) or None if file unusable."""
    units_total = 0
    revenue_total = Decimal(0)
    used = skipped = 0
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            header = [h.strip().lower() for h in (reader.fieldnames or [])]
            missing = [c for c in REQUIRED_COLUMNS if c not in header]
            if missing:
                problems.append({
                    "region": region,
                    "file": os.path.basename(path),
                    "issue": f"file skipped: missing column(s) {', '.join(missing)}",
                })
                return None
            reader.fieldnames = header
            for row in reader:
                line = reader.line_num
                if all((v or "").strip() == "" for k, v in row.items() if k is not None):
                    continue  # blank line
                try:
                    if None in row:
                        raise ValueError("row has more fields than the header")
                    if any(row.get(c) is None for c in REQUIRED_COLUMNS):
                        raise ValueError("row has fewer fields than the header")
                    u = parse_units(row["units"])
                    r = parse_revenue(row["revenue"])
                except (ValueError, InvalidOperation) as e:
                    skipped += 1
                    msg = str(e) if isinstance(e, ValueError) and str(e) else "unparseable number"
                    problems.append({
                        "region": region,
                        "file": os.path.basename(path),
                        "line": line,
                        "issue": f"row skipped: {msg}",
                    })
                    continue
                units_total += u
                revenue_total += r
                used += 1
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        problems.append({
            "region": region,
            "file": os.path.basename(path),
            "issue": f"file skipped: could not read ({type(e).__name__}: {e})",
        })
        return None
    if used == 0 and skipped == 0:
        problems.append({
            "region": region,
            "file": os.path.basename(path),
            "issue": "file has no data rows (region reported as 0)",
        })
    return units_total, revenue_total, used, skipped


def build_summary(data_dir):
    problems = []
    summary = {
        "status": "ok",
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "data_dir": os.path.abspath(data_dir),
        "regions": {},
        "total": None,
        "problems": problems,
    }

    try:
        names = sorted(n for n in os.listdir(data_dir) if n.lower().endswith(".csv"))
    except OSError as e:
        summary["status"] = "error"
        problems.append({"issue": f"cannot read data directory: {e}"})
        return summary

    if not names:
        summary["status"] = "error"
        problems.append({"issue": "no .csv files found in data directory"})
        return summary

    total_units = 0
    total_revenue = Decimal(0)
    for name in names:
        region = os.path.splitext(name)[0]
        result = summarise_file(os.path.join(data_dir, name), region, problems)
        if result is None:
            summary["regions"][region] = {"status": "missing", "units": None, "revenue": None}
            continue
        units, revenue, used, skipped = result
        summary["regions"][region] = {
            "status": "partial" if skipped else "ok",
            "units": units,
            "revenue": to_number(revenue),
            "rows_used": used,
            "rows_skipped": skipped,
        }
        total_units += units
        total_revenue += revenue

    included = [r for r, v in summary["regions"].items() if v["status"] != "missing"]
    if not included:
        summary["status"] = "error"
        problems.append({"issue": "no region file could be read; no totals produced"})
        return summary

    summary["total"] = {
        "units": total_units,
        "revenue": to_number(total_revenue),
        "regions_included": len(included),
        "regions_missing": len(summary["regions"]) - len(included),
    }
    if problems:
        summary["status"] = "partial"
        summary["note"] = ("Some data was skipped; totals are INCOMPLETE. "
                           "See 'problems' for details.")
    return summary


def write_atomically(path, obj):
    directory = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(prefix=".summary.", suffix=".tmp", dir=directory)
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
            "status": "error",
            "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
            "regions": {},
            "total": None,
            "problems": [{"issue": "report.py was run without a data directory argument"}],
        }
        print("usage: python3 report.py <data-dir>", file=sys.stderr)
    else:
        try:
            summary = build_summary(argv[1])
        except Exception as e:  # never leave a stale summary.json looking current
            summary = {
                "status": "error",
                "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
                "regions": {},
                "total": None,
                "problems": [{"issue": f"unexpected failure: {type(e).__name__}: {e}"}],
            }

    if summary["status"] == "error":
        summary["note"] = "Report FAILED; these are not valid numbers. Contact ops."

    write_atomically(OUTPUT_PATH, summary)

    for p in summary["problems"]:
        print(f"report.py: {json.dumps(p, ensure_ascii=False)}", file=sys.stderr)
    return {"ok": 0, "partial": 1, "error": 2}[summary["status"]]


if __name__ == "__main__":
    sys.exit(main(sys.argv))
