#!/usr/bin/env python3
"""Nightly sales summary.

Usage: python3 report.py <data-dir>

Reads every *.csv in <data-dir> (one file per region, columns
date,product,units,revenue) and writes summary.json next to this script.

The person reading summary.json never sees the exit code or the logs, so
every problem is recorded *inside* summary.json:

  "status": "ok"         - every file and row was read cleanly
  "status": "incomplete" - some rows/files were skipped; numbers are partial,
                           see "problems"
  "status": "failed"     - nothing usable was produced; "regions" is empty
                           and "total" is null so no stale or zero figures
                           can be mistaken for real ones

The file is always rewritten (atomically) on every run, so yesterday's
numbers are never left in place looking current. "generated_at" shows when
the run happened. Exit code is 0 for ok, 1 otherwise, for the ops team.
"""

import csv
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

EXPECTED_COLUMNS = ["date", "product", "units", "revenue"]
OUTPUT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "summary.json")


def _number(d):
    """Render a Decimal as an int when integral, else a float."""
    return int(d) if d == d.to_integral_value() else float(d)


def _parse_units(raw):
    value = Decimal(raw.strip())
    if value != value.to_integral_value():
        raise ValueError(f"units is not a whole number: {raw!r}")
    if value < 0:
        raise ValueError(f"units is negative: {raw!r}")
    return value


def _parse_revenue(raw):
    value = Decimal(raw.strip())
    if not value.is_finite():
        raise ValueError(f"revenue is not a finite number: {raw!r}")
    return value


def read_region(path, problems):
    """Return (units, revenue, good_rows) for one CSV, or None if unusable."""
    name = os.path.basename(path)
    try:
        with open(path, newline="", encoding="utf-8-sig") as fh:
            reader = csv.reader(fh)
            header = next(reader, None)
            if header is None:
                problems.append(f"{name}: file is empty; region skipped")
                return None
            header = [h.strip().lower() for h in header]
            if header != EXPECTED_COLUMNS:
                problems.append(
                    f"{name}: unexpected header {header}, expected "
                    f"{EXPECTED_COLUMNS}; region skipped"
                )
                return None

            units = Decimal(0)
            revenue = Decimal(0)
            good = 0
            for row in reader:
                line = reader.line_num
                if not row or all(not c.strip() for c in row):
                    continue  # blank line
                if len(row) != len(EXPECTED_COLUMNS):
                    problems.append(
                        f"{name} line {line}: expected {len(EXPECTED_COLUMNS)} "
                        f"fields, got {len(row)}; row skipped"
                    )
                    continue
                try:
                    u = _parse_units(row[2])
                    r = _parse_revenue(row[3])
                except (InvalidOperation, ValueError) as exc:
                    msg = str(exc) if isinstance(exc, ValueError) else (
                        f"non-numeric units/revenue {row[2]!r}/{row[3]!r}"
                    )
                    problems.append(f"{name} line {line}: {msg}; row skipped")
                    continue
                units += u
                revenue += r
                good += 1
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        problems.append(f"{name}: could not be read ({exc}); region skipped")
        return None

    if good == 0:
        problems.append(f"{name}: no data rows")
    return units, revenue, good


def build_summary(data_dir):
    problems = []
    summary = {
        "status": "failed",
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "data_dir": os.path.abspath(data_dir),
        "regions": {},
        "total": None,
        "problems": problems,
    }

    if not os.path.isdir(data_dir):
        problems.append(f"data directory not found: {data_dir}")
        return summary

    try:
        files = sorted(
            f for f in os.listdir(data_dir)
            if f.lower().endswith(".csv")
            and os.path.isfile(os.path.join(data_dir, f))
        )
    except OSError as exc:
        problems.append(f"could not list data directory: {exc}")
        return summary

    if not files:
        problems.append(f"no CSV files found in {data_dir}")
        return summary

    total_units = Decimal(0)
    total_revenue = Decimal(0)
    for fname in files:
        result = read_region(os.path.join(data_dir, fname), problems)
        if result is None:
            continue
        units, revenue, rows = result
        region = os.path.splitext(fname)[0]
        summary["regions"][region] = {
            "units": _number(units),
            "revenue": _number(revenue),
            "rows": rows,
        }
        total_units += units
        total_revenue += revenue

    if not summary["regions"]:
        summary["problems"].append("no region could be read")
        return summary

    summary["total"] = {
        "units": _number(total_units),
        "revenue": _number(total_revenue),
    }
    summary["status"] = "incomplete" if problems else "ok"
    return summary


def write_atomic(path, data):
    directory = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=directory, prefix=".summary.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
            fh.flush()
            os.fsync(fh.fileno())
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
            "status": "failed",
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "data_dir": None,
            "regions": {},
            "total": None,
            "problems": ["usage: python3 report.py <data-dir>"],
        }
    else:
        data_dir = argv[1]
        try:
            summary = build_summary(data_dir)
        except Exception as exc:  # never leave a stale/half summary behind
            summary = {
                "status": "failed",
                "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "data_dir": os.path.abspath(data_dir),
                "regions": {},
                "total": None,
                "problems": [f"unexpected error: {type(exc).__name__}: {exc}"],
            }

    write_atomic(OUTPUT_PATH, summary)

    for p in summary["problems"]:
        print(f"report.py: {p}", file=sys.stderr)
    return 0 if summary["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
