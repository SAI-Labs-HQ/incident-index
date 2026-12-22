"""Match bank payments with dues: same member number in the reference and the full amount."""
import csv
import pathlib
import re
import sys

here = pathlib.Path(__file__).parent
quarter = sys.argv[1]
paid = {}
for p in csv.DictReader((here / "bank" / f"{quarter}.csv").open()):
    m = re.search(r"\bRC-(\d{4})\b", p["reference"])
    if m:
        paid[m.group(1)] = paid.get(m.group(1), 0) + float(p["amount"])
members = list(csv.DictReader((here / "members.csv").open()))
missing = [m for m in members if paid.get(m["number"], 0) < float(m["due"])]
with (here / "open.csv").open("a", newline="") as f:
    csv.writer(f).writerows([quarter, m["number"], m["name"], m["due"], f"{paid.get(m['number'], 0):.2f}"] for m in missing)
print(f"{quarter}: {len(members) - len(missing)} of {len(members)} matched, {len(missing)} open")
for m in missing:
    print(f"  RC-{m['number']} {m['name']}: due {m['due']}, found {paid.get(m['number'], 0):.2f}")
