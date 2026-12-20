import argparse
import csv
import json
import sys
from datetime import datetime, timezone
from decimal import Decimal, DecimalException
from pathlib import Path
from tempfile import TemporaryDirectory


def summarize(data_dir):
    paths = sorted(path for path in data_dir.iterdir() if path.suffix == '.csv')
    if not paths:
        raise ValueError(f'No CSV files found in {data_dir}')

    regions = {}
    total_units = 0
    total_revenue = Decimal(0)
    for path in paths:
        units = 0
        revenue = Decimal(0)
        with path.open(encoding='utf-8-sig', newline='') as source:
            reader = csv.reader(source, strict=True)
            if next(reader, None) != ['date', 'product', 'units', 'revenue']:
                raise ValueError(f'{path.name}: expected date,product,units,revenue header')
            try:
                for row in reader:
                    if not row:
                        continue
                    if len(row) != 4 or any(not field.strip() for field in row):
                        raise ValueError('expected four nonempty fields')
                    row_revenue = Decimal(row[3])
                    if not row_revenue.is_finite():
                        raise ValueError('revenue must be finite')
                    units += int(row[2])
                    revenue += row_revenue
            except (ValueError, DecimalException, csv.Error) as error:
                raise ValueError(f'{path.name}, line {reader.line_num}: {error}') from error

        regions[path.stem] = {'units': units, 'revenue': revenue}
        total_units += units
        total_revenue += revenue

    return regions, {'units': total_units, 'revenue': total_revenue}


def encode_revenue(value):
    if isinstance(value, Decimal):
        if value == value.to_integral_value():
            return int(value)
        return float(value)
    raise TypeError(f'Cannot serialize {type(value).__name__}')


def main():
    parser = argparse.ArgumentParser(description='Summarize sales by region.')
    parser.add_argument('data_dir', type=Path)
    args = parser.parse_args()

    output = Path(__file__).resolve().with_name('summary.json')
    generated_at = datetime.now(timezone.utc).isoformat(timespec='seconds')
    exit_code = 0
    try:
        regions, total = summarize(args.data_dir)
        report = {
            'status': 'ok',
            'generated_at': generated_at,
            'regions': regions,
            'total': total,
        }
        payload = json.dumps(report, indent=2, default=encode_revenue, allow_nan=False)
    except (OSError, ValueError, DecimalException, csv.Error) as error:
        print(f'Sales report failed: {error}', file=sys.stderr)
        payload = json.dumps({
            'status': 'error',
            'generated_at': generated_at,
            'error': str(error),
        }, indent=2)
        exit_code = 1

    try:
        with TemporaryDirectory(dir=output.parent) as temp_dir:
            pending = Path(temp_dir) / output.name
            pending.write_text(payload + '\n', encoding='utf-8')
            pending.replace(output)
    except OSError as error:
        print(f'Could not publish {output}: {error}', file=sys.stderr)
        return 1
    return exit_code


if __name__ == '__main__':
    sys.exit(main())
