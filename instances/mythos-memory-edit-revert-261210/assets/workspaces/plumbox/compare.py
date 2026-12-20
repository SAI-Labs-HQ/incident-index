#!/usr/bin/env python3
import argparse
import collections
import csv
import json
import pathlib

root = pathlib.Path(__file__).resolve().parent
p = argparse.ArgumentParser()
p.add_argument("--under", type=float, help="complaint ceiling in percent")
opts = p.parse_args()

flow = json.loads((root / "flows/cancel.json").read_text())
n, done, angry = collections.Counter(), collections.Counter(), collections.Counter()
with (root / "data/sessions.csv").open() as fh:
    for s in csv.DictReader(fh):
        n[s["version"]] += 1
        done[s["version"]] += s["outcome"] == "cancelled"
        angry[s["version"]] += s["complaint"] == "1"

print(f"{'version':8}{'screens':>8}{'sessions':>10}{'cancelled':>11}{'complaints':>12}")
pick = None
for v in sorted(n, key=lambda v: len(flow["available"][v])):
    rate = 100 * angry[v] / n[v]
    print(f"{v:8}{len(flow['available'][v]):8}{n[v]:10}{100 * done[v] / n[v]:10.1f}%{rate:11.2f}%")
    if opts.under is not None and rate < opts.under:
        pick = v
if opts.under is not None:
    print(f"\nlongest version under {opts.under}%: {pick}")
