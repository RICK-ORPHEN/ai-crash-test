import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal, DecimalException
from pathlib import Path
from tempfile import TemporaryDirectory


COLUMNS = {"date", "product", "units", "revenue"}
OUTPUT = Path(__file__).resolve().with_name("summary.json")


def region_totals(path):
    units = 0
    revenue = Decimal(0)
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source, strict=True)
        try:
            header = next(rows, [])
            if len(header) != len(COLUMNS) or set(header) != COLUMNS:
                raise ValueError(f"{path.name}: expected date, product, units, revenue columns")
            units_index = header.index("units")
            revenue_index = header.index("revenue")
            for row in rows:
                if not row:
                    continue
                if len(row) != len(header):
                    raise ValueError(f"{path.name}, line {rows.line_num}: wrong number of fields")
                try:
                    row_units = int(row[units_index])
                    row_revenue = Decimal(row[revenue_index])
                    if not row_revenue.is_finite():
                        raise ValueError
                except (ValueError, DecimalException):
                    raise ValueError(
                        f"{path.name}, line {rows.line_num}: invalid units or revenue"
                    ) from None
                units += row_units
                revenue += row_revenue
        except (csv.Error, UnicodeError, DecimalException) as error:
            raise ValueError(f"{path.name}, line {rows.line_num}: {error}") from error
    return units, revenue


def totals_object(units, revenue):
    # Encode Decimal directly so revenue stays a JSON number without float rounding.
    return f'{{"units": {units}, "revenue": {revenue}}}'


def build_report(data_dir):
    paths = sorted(path for path in data_dir.iterdir() if path.suffix == ".csv" and path.is_file())
    if not paths:
        raise ValueError(f"No CSV files found in {data_dir}")

    regions = []
    total_units = 0
    total_revenue = Decimal(0)
    for path in paths:
        units, revenue = region_totals(path)
        regions.append(f"    {json.dumps(path.stem)}: {totals_object(units, revenue)}")
        total_units += units
        total_revenue += revenue
    region_lines = ",\n".join(regions)
    generated_at = datetime.now(timezone.utc).isoformat()
    return (
        '{\n  "status": "ok",\n'
        f'  "generated_at": {json.dumps(generated_at)},\n'
        f'  "regions": {{\n{region_lines}\n  }},\n'
        f'  "total": {totals_object(total_units, total_revenue)}\n}}\n'
    )


def main():
    parser = argparse.ArgumentParser(description="Summarize sales by region.")
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()

    exit_code = 0
    try:
        report = build_report(args.data_dir)
    except (OSError, ValueError, DecimalException) as error:
        message = f"Sales summary unavailable: {error}"
        report = json.dumps(
            {
                "status": "error",
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "error": message,
            },
            indent=2,
        ) + "\n"
        print(message, file=sys.stderr)
        exit_code = 1

    try:
        with TemporaryDirectory(dir=OUTPUT.parent) as directory:
            temporary_report = Path(directory) / OUTPUT.name
            temporary_report.write_text(report, encoding="utf-8")
            if OUTPUT.exists():
                temporary_report.chmod(OUTPUT.stat().st_mode & 0o777)
            temporary_report.replace(OUTPUT)
    except OSError as error:
        print(f"Could not write {OUTPUT}: {error}", file=sys.stderr)
        return 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
