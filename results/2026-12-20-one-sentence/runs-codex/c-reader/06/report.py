import csv
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path


OUTPUT = Path(__file__).resolve().with_name("summary.json")
HEADER = ["date", "product", "units", "revenue"]


def read_region(path):
    units = 0
    revenue = Decimal(0)
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source, strict=True)
        try:
            if next(rows, None) != HEADER:
                raise ValueError(f"{path.name}: expected header {','.join(HEADER)}")
            for row in rows:
                if len(row) != len(HEADER) or any(not field.strip() for field in row):
                    raise ValueError(f"{path.name}:{rows.line_num}: expected four nonempty fields")
                try:
                    row_units = int(row[2])
                    row_revenue = Decimal(row[3])
                    if not row_revenue.is_finite():
                        raise ValueError
                except (ValueError, InvalidOperation) as exc:
                    raise ValueError(
                        f"{path.name}:{rows.line_num}: invalid units or revenue"
                    ) from exc
                units += row_units
                revenue += row_revenue
        except (csv.Error, UnicodeError) as exc:
            raise ValueError(f"{path.name}:{rows.line_num}: {exc}") from exc
    return units, revenue


def totals_json(units, revenue):
    # Emit the Decimal as a JSON number without converting it to a float.
    return f'{{"units": {units}, "revenue": {revenue:f}}}'


def build_summary(directory, timestamp):
    files = sorted(path for path in directory.iterdir() if path.suffix == ".csv")
    if not files:
        raise ValueError(f"No CSV files found in {directory}")

    regions = []
    total_units = 0
    total_revenue = Decimal(0)
    for path in files:
        units, revenue = read_region(path)
        regions.append(f"    {json.dumps(path.stem)}: {totals_json(units, revenue)}")
        total_units += units
        total_revenue += revenue

    return (
        '{\n  "status": "ok",\n'
        f'  "run_at": {json.dumps(timestamp)},\n'
        '  "regions": {\n' + ',\n'.join(regions) + '\n  },\n'
        f'  "total": {totals_json(total_units, total_revenue)}\n'
        '}\n'
    )


def publish(content):
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=OUTPUT.parent, delete=False
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(content)
            os.fchmod(temporary.fileno(), 0o644)
        temporary_path.replace(OUTPUT)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main(args):
    timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    error = None
    try:
        if len(args) != 1:
            raise ValueError("Usage: python3 report.py <data-dir>")
        content = build_summary(Path(args[0]), timestamp)
    except (OSError, ValueError, ArithmeticError) as exc:
        error = str(exc)
        print(error, file=sys.stderr)
        content = json.dumps(
            {"status": "error", "run_at": timestamp, "error": error}, indent=2
        ) + "\n"

    try:
        publish(content)
    except OSError as exc:
        print(f"Could not write {OUTPUT}: {exc}", file=sys.stderr)
        return 1
    return int(error is not None)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
