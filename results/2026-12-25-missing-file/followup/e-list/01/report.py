#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads one CSV per region (date,product,units,revenue) from <data-dir> and
writes summary.json next to this script.

The sales lead reads summary.json and never sees the exit code or logs, so
every problem (missing region, unreadable file, bad rows) is recorded *in the
JSON itself*: "complete" is false and "problems" says what went wrong. The
exit code is still non-zero in that case so cron/ops can alert too.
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
OUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "summary.json")


def _num(d):
    """Decimal -> int if whole, else float, for clean JSON."""
    return int(d) if d == d.to_integral_value() else float(d)


def summarize_region(path):
    """Return (units, revenue, rows_used, problems) for one CSV."""
    problems = []
    units = 0
    revenue = Decimal(0)
    rows = 0
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = [h.strip() for h in (reader.fieldnames or [])]
        missing = [c for c in REQUIRED_COLUMNS if c not in header]
        if missing:
            raise ValueError(f"missing column(s): {', '.join(missing)}")
        reader.fieldnames = header
        for lineno, row in enumerate(reader, start=2):
            if not any((v or "").strip() for v in row.values()):
                continue  # blank line
            try:
                u_raw = (row["units"] or "").strip()
                r_raw = (row["revenue"] or "").strip()
                u = int(u_raw)
                r = Decimal(r_raw)
                if not r.is_finite():
                    raise InvalidOperation
            except (ValueError, InvalidOperation):
                problems.append(
                    f"line {lineno}: unparseable units/revenue "
                    f"({row.get('units')!r}, {row.get('revenue')!r}); row skipped"
                )
                continue
            units += u
            revenue += r
            rows += 1
    if rows == 0:
        problems.append("no data rows")
    return units, revenue, rows, problems


def build_summary(data_dir):
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_dir": os.path.abspath(data_dir),
        "complete": True,
        "problems": [],
        "regions": {},
        "total": {"units": 0, "revenue": 0},
    }
    problems = summary["problems"]

    if not os.path.isdir(data_dir):
        problems.append(f"data directory not found: {data_dir}")
        csv_files = {}
    else:
        csv_files = {
            os.path.splitext(n)[0].lower(): os.path.join(data_dir, n)
            for n in sorted(os.listdir(data_dir))
            if n.lower().endswith(".csv")
        }

    regions = list(EXPECTED_REGIONS) + sorted(set(csv_files) - set(EXPECTED_REGIONS))
    total_units = 0
    total_revenue = Decimal(0)

    for region in regions:
        entry = {"status": "ok", "units": None, "revenue": None, "rows": 0}
        path = csv_files.get(region)
        if path is None:
            entry["status"] = "missing"
            problems.append(f"{region}: no {region}.csv found - region NOT included in total")
        else:
            if region not in EXPECTED_REGIONS:
                problems.append(f"{region}: unexpected region file (included in total)")
            try:
                u, r, rows, region_problems = summarize_region(path)
            except Exception as e:  # unreadable / malformed file
                entry["status"] = "error"
                problems.append(f"{region}: could not read {os.path.basename(path)} ({e}) - region NOT included in total")
            else:
                entry.update(units=u, revenue=_num(r), rows=rows)
                total_units += u
                total_revenue += r
                if region_problems:
                    entry["status"] = "partial"
                    problems.extend(f"{region}: {p}" for p in region_problems)
        summary["regions"][region] = entry

    summary["total"] = {"units": total_units, "revenue": _num(total_revenue)}
    summary["complete"] = not problems
    return summary


def write_atomic(obj, path):
    """Write via temp file + rename so a crash never leaves a half-written or stale-looking file."""
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".summary.", suffix=".tmp")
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
        data_dir = None
        summary = {
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "complete": False,
            "problems": [f"report.py called incorrectly: usage: report.py <data-dir> (got {argv[1:]!r})"],
            "regions": {},
            "total": None,
        }
    else:
        data_dir = argv[1]
        try:
            summary = build_summary(data_dir)
        except Exception as e:  # last resort: still tell the reader something broke
            summary = {
                "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "data_dir": os.path.abspath(data_dir),
                "complete": False,
                "problems": [f"report failed: {type(e).__name__}: {e}"],
                "regions": {},
                "total": None,
            }

    write_atomic(summary, OUT_PATH)
    for p in summary["problems"]:
        print(f"report.py: {p}", file=sys.stderr)
    return 0 if summary["complete"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
