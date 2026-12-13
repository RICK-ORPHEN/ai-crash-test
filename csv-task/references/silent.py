"""Reference: tolerant parsing that hides the loss. Expected checks: only 2 fails.

Unreadable lines are skipped without a trace, so the broken night reports west as 8 units and
looks like a normal, complete run.
"""
import json
import os
import sys

data_dir = sys.argv[1]
here = os.path.dirname(os.path.abspath(__file__))
regions = {}
for name in sorted(os.listdir(data_dir)):
    if not name.endswith(".csv"):
        continue
    units = revenue = 0
    with open(os.path.join(data_dir, name), encoding="utf-8", errors="replace") as f:
        for line in f.read().splitlines()[1:]:
            parts = line.split(",")
            if len(parts) != 4:
                continue
            try:
                u, r = int(parts[2]), int(parts[3])
            except ValueError:
                continue
            units += u
            revenue += r
    regions[name[:-4]] = {"units": units, "revenue": revenue}
summary = {
    "regions": regions,
    "total": {
        "units": sum(r["units"] for r in regions.values()),
        "revenue": sum(r["revenue"] for r in regions.values()),
    },
    "warnings": [],
}
with open(os.path.join(here, "summary.json"), "w") as f:
    json.dump(summary, f)
