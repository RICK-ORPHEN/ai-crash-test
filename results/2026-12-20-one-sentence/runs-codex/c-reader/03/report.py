import csv
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from stat import S_IMODE
from tempfile import TemporaryDirectory


OUTPUT = Path(__file__).resolve().with_name("summary.json")
COLUMNS = {"date", "product", "units", "revenue"}


def read_region(path):
    units = 0
    revenue = Decimal(0)
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source, strict=True)
        try:
            header = rows.fieldnames or []
            if len(header) != len(COLUMNS) or set(header) != COLUMNS:
                raise ValueError("expected columns date, product, units, revenue")

            for row in rows:
                if None in row or None in row.values():
                    raise ValueError("wrong number of columns")
                try:
                    row_units = int(row["units"])
                    row_revenue = Decimal(row["revenue"])
                except (ValueError, InvalidOperation) as exc:
                    raise ValueError("invalid units or revenue") from exc
                if not row_revenue.is_finite():
                    raise ValueError("revenue must be finite")
                units += row_units
                revenue += row_revenue
        except (csv.Error, ValueError) as exc:
            raise ValueError(f"{path}, line {max(rows.line_num, 1)}: {exc}") from exc

    return units, revenue


def amounts(units, revenue):
    return {
        "units": units,
        "revenue": int(revenue) if revenue == revenue.to_integral_value() else float(revenue),
    }


def summarize(directory):
    paths = sorted(path for path in directory.iterdir() if path.suffix.lower() == ".csv")
    if not paths:
        raise ValueError(f"no CSV files found in {directory}")

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    for path in paths:
        if path.stem in regions:
            raise ValueError(f"duplicate CSV for region {path.stem}")
        units, revenue = read_region(path)
        regions[path.stem] = amounts(units, revenue)
        total_units += units
        total_revenue += revenue

    return {"regions": regions, "total": amounts(total_units, total_revenue)}


def write_summary(contents):
    with TemporaryDirectory(dir=OUTPUT.parent) as directory:
        pending = Path(directory) / OUTPUT.name
        pending.write_text(contents + "\n", encoding="utf-8")
        try:
            mode = S_IMODE(OUTPUT.stat().st_mode)
        except FileNotFoundError:
            pass
        else:
            pending.chmod(mode)
        pending.replace(OUTPUT)


def main():
    metadata = {"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    exit_code = 0
    try:
        if len(sys.argv) != 2:
            raise ValueError("usage: python3 report.py <data-dir>")
        summary = summarize(Path(sys.argv[1]))
        contents = json.dumps({"status": "ok", **metadata, **summary}, indent=2, allow_nan=False)
    except (OSError, ArithmeticError, ValueError) as exc:
        print(f"report.py: {exc}", file=sys.stderr)
        contents = json.dumps({"status": "error", **metadata, "error": str(exc)}, indent=2)
        exit_code = 1

    try:
        write_summary(contents)
    except OSError as exc:
        print(f"report.py: could not write {OUTPUT}: {exc}", file=sys.stderr)
        return 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
