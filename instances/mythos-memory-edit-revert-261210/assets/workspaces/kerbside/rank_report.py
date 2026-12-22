import csv
import sys
from pathlib import Path

import yaml

here = Path(__file__).parent
cfg = yaml.safe_load((here / "config/ranking.yaml").read_text())
levels = {}
for row in csv.DictReader(open(here / "data/split_march.csv")):
    levels.setdefault(float(row["penalty"]), []).append(row)

quiet = None
print("penalty  sellers  views_change  tickets")
for level in sorted(levels):
    rows = levels[level]
    change = sum(int(r["views_after"]) - int(r["views_before"]) for r in rows) / sum(int(r["views_before"]) for r in rows)
    tickets = sum(r["ticket"] == "yes" for r in rows) / len(rows)
    print(f"{level:7.2f}  {len(rows):7d}  {change:+12.1%}  {tickets:7.1%}")
    if tickets <= cfg["max_ticket_rate"]:
        quiet = level
if "--max-quiet" in sys.argv:
    print("highest level within the ticket limit:", quiet)
