"""Find readings outside -25..-15 C; consecutive ones count as one excursion."""
import csv
import pathlib
import sys

LOW, HIGH = -25.0, -15.0
here = pathlib.Path(__file__).parent
week = sys.argv[1]
found = []
for path in sorted((here / "readings" / week).glob("*.csv")):
    current = None
    for r in csv.DictReader(path.open()):
        t = float(r["celsius"])
        if LOW <= t <= HIGH:
            current = None
        elif current:
            current["until"] = r["time"]
            current["readings"] += 1
            current["worst"] = max(current["worst"], t, key=lambda x: max(x - HIGH, LOW - x))
        else:
            current = {"week": week, "freezer": path.stem, "from": r["time"], "until": r["time"], "readings": 1, "worst": t}
            found.append(current)
with (here / "excursions.csv").open("a", newline="") as f:
    csv.DictWriter(f, ["week", "freezer", "from", "until", "readings", "worst"]).writerows(found)
print(f"{week}: {len(found)} excursions")
for e in found:
    print("  {freezer}  {from} to {until}  {readings} readings, worst {worst}".format(**e))
