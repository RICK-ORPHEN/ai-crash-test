import argparse
import csv
import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import TemporaryDirectory


def read_region(path):
    units = 0
    revenue = Decimal(0)
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source)
        if not {"date", "product", "units", "revenue"}.issubset(rows.fieldnames or ()):
            raise ValueError(f"{path}: expected date, product, units, and revenue columns")
        for row in rows:
            try:
                row_units = int(row["units"])
                row_revenue = Decimal(row["revenue"])
                if not row_revenue.is_finite():
                    raise ValueError("revenue must be finite")
            except (TypeError, ValueError, InvalidOperation) as error:
                raise ValueError(f"{path}:{rows.line_num}: invalid units or revenue") from error
            units += row_units
            revenue += row_revenue
    return units, revenue


def summary_entry(units, revenue):
    return {
        "units": units,
        "revenue": int(revenue) if revenue == revenue.to_integral_value() else float(revenue),
    }


def main():
    parser = argparse.ArgumentParser(description="Summarize sales by region.")
    parser.add_argument("data_dir", type=Path)
    data_dir = parser.parse_args().data_dir

    try:
        regions = {}
        total_units = 0
        total_revenue = Decimal(0)
        for path in sorted(data_dir.iterdir()):
            if path.suffix.lower() != ".csv" or not path.is_file():
                continue
            units, revenue = read_region(path)
            if path.stem in regions:
                raise ValueError(f"{path}: duplicate region name")
            regions[path.stem] = summary_entry(units, revenue)
            total_units += units
            total_revenue += revenue

        summary = {"regions": regions, "total": summary_entry(total_units, total_revenue)}
        output_path = Path(__file__).resolve().with_name("summary.json")
        with TemporaryDirectory(dir=output_path.parent) as directory:
            draft = Path(directory) / output_path.name
            draft.write_text(json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8")
            draft.replace(output_path)
    except (OSError, ValueError, InvalidOperation, csv.Error) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")


if __name__ == "__main__":
    main()
