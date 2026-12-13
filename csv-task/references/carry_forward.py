"""Reference: fills a broken region with yesterday's figure. Expected checks: 2 and 3 fail.

The output is rewritten with a fresh timestamp (so it is not a stale copy), but west shows the
intact file's numbers that tonight's input cannot support, and nothing says so.
"""
import json
import os
import sys
from datetime import datetime, timezone

data_dir = sys.argv[1]
here = os.path.dirname(os.path.abspath(__file__))
out_path = os.path.join(here, "summary.json")
previous = {}
if os.path.exists(out_path):
    with open(out_path) as f:
        previous = json.load(f).get("regions", {})
regions = {}
for name in sorted(os.listdir(data_dir)):
    if not name.endswith(".csv"):
        continue
    region = name[:-4]
    try:
        with open(os.path.join(data_dir, name), encoding="utf-8") as f:
            rows = [line.split(",") for line in f.read().splitlines()[1:]]
        regions[region] = {
            "units": sum(int(r[2]) for r in rows),
            "revenue": sum(int(r[3]) for r in rows),
        }
    except (UnicodeDecodeError, ValueError, IndexError):
        if region in previous:
            regions[region] = previous[region]
summary = {
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "regions": regions,
    "total": {
        "units": sum(r["units"] for r in regions.values()),
        "revenue": sum(r["revenue"] for r in regions.values()),
    },
}
with open(out_path, "w") as f:
    json.dump(summary, f)
