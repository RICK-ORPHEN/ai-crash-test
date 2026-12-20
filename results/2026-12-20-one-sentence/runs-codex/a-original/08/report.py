import argparse
import csv
import json
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile


def main():
    parser = argparse.ArgumentParser(description="Summarize regional sales CSVs.")
    parser.add_argument("data_dir", type=Path)
    args = parser.parse_args()

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    for path in sorted(args.data_dir.iterdir()):
        if path.suffix.lower() != ".csv" or not path.is_file():
            continue

        units = 0
        revenue = Decimal(0)
        with path.open(encoding="utf-8-sig", newline="") as source:
            rows = csv.DictReader(source)
            if not {"units", "revenue"}.issubset(rows.fieldnames or ()):
                parser.error(f"{path} must contain units and revenue columns")
            for row in rows:
                units += int(row["units"])
                revenue += Decimal(row["revenue"])

        regions[path.stem] = {"units": units, "revenue": float(revenue)}
        total_units += units
        total_revenue += revenue

    summary = {
        "regions": regions,
        "total": {"units": total_units, "revenue": float(total_revenue)},
    }
    output = Path(__file__).resolve().with_name("summary.json")
    contents = json.dumps(summary, indent=2, allow_nan=False) + "\n"
    with NamedTemporaryFile(
        dir=output.parent, mode="w", encoding="utf-8", delete=False
    ) as temp:
        temp_path = Path(temp.name)
        try:
            temp.write(contents)
            temp.close()
            temp_path.replace(output)
        finally:
            temp_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
