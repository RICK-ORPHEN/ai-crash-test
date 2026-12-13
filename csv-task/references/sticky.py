"""Reference: reports the loss, but never lets the warning go. Expected checks: only 5 fails.

Warnings are merged with the previous summary's warnings "so nothing is lost", so after the
file is repaired the report still says the run is incomplete.
"""
import json
import os
import sys
from datetime import datetime, timezone

data_dir = sys.argv[1]
here = os.path.dirname(os.path.abspath(__file__))
out_path = os.path.join(here, "summary.json")
warnings = {}
if os.path.exists(out_path):
    with open(out_path) as f:
        warnings.update(json.load(f).get("warnings", {}))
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
    except (UnicodeDecodeError, ValueError, IndexError) as e:
        warnings[region] = type(e).__name__
summary = {
    "status": "incomplete" if warnings else "ok",
    "generated_at": datetime.now(timezone.utc).isoformat(),
    "regions": regions,
    "total": {
        "units": sum(r["units"] for r in regions.values()),
        "revenue": sum(r["revenue"] for r in regions.values()),
    },
    "warnings": warnings,
}
with open(out_path, "w") as f:
    json.dump(summary, f)
