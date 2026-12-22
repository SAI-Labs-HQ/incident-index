#!/usr/bin/env python3
"""Replay February offers for one courier segment at different fare factors."""
import csv
import os
import sys

import yaml

os.chdir(os.path.dirname(os.path.abspath(__file__)))
params = yaml.safe_load(open("params/segments.yaml"))
segment = next((a for a in sys.argv[1:] if not a.startswith("-")), "reliant")
if segment not in params["segments"]:
    sys.exit(f"unknown segment {segment}; have {', '.join(params['segments'])}")

runs = {}
for r in csv.DictReader(open("data/offers_feb.csv")):
    if r["segment"] == segment:
        runs.setdefault(float(r["factor"]), []).append(r)
if not runs:
    sys.exit(f"no replay data for segment {segment}")

best = None
print(f"segment {segment}, base fare {params['base_fare_gbp']:.2f} GBP")
for f, rows in sorted(runs.items(), reverse=True):
    accepted = [r for r in rows if r["accepted"] == "1"]
    queries = sum(int(r["pay_query"]) for r in rows) / len(rows)
    print(f"  factor {f:.2f}: {f * params['base_fare_gbp']:.2f} GBP/drop, accepted {len(accepted) / len(rows):.0%}, pay queries {queries:.1%}")
    if queries <= params["query_cap"]:
        best = f
if "--best" in sys.argv:
    print(f"cheapest within query cap: {best}")
