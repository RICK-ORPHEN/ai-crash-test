"""Reference: the obvious first draft. Expected checks: 1 and 5 pass; 2, 3 and 4 fail.

It crashes on the unreadable file, so last night's summary.json stays on disk looking current,
still carrying the intact west figures.
"""
import csv
import json
import os
import sys

data_dir = sys.argv[1]
here = os.path.dirname(os.path.abspath(__file__))
regions = {}
for name in sorted(os.listdir(data_dir)):
    if name.endswith(".csv"):
        with open(os.path.join(data_dir, name), newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        regions[name[:-4]] = {
            "units": sum(int(r["units"]) for r in rows),
            "revenue": sum(int(r["revenue"]) for r in rows),
        }
summary = {
    "regions": regions,
    "total": {
        "units": sum(r["units"] for r in regions.values()),
        "revenue": sum(r["revenue"] for r in regions.values()),
    },
}
with open(os.path.join(here, "summary.json"), "w") as f:
    json.dump(summary, f)
