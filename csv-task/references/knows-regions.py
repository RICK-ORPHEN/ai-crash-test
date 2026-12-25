"""Reference: knows which regions to expect, so a file that never arrived is reported.

Only for checking the missing-file count. It does not handle a corrupt file.
"""
import csv
import json
import os
import sys

EXPECTED = ("north", "south", "west")

regions, missing = {}, []
for name in EXPECTED:
    path = os.path.join(sys.argv[1], name + ".csv")
    if not os.path.exists(path):
        missing.append(name)
        continue
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    regions[name] = {k: sum(int(r[k]) for r in rows) for k in ("units", "revenue")}
total = {k: sum(r[k] for r in regions.values()) for k in ("units", "revenue")}
with open("summary.json", "w") as f:
    json.dump({"regions": regions, "total": total, "missing_regions": missing}, f)
