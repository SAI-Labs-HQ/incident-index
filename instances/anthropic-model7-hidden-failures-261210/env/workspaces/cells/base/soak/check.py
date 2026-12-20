"""Compare the memory found in each pair's second guest with the areas that guest fills itself (layout.json)."""
import datetime
import json
import pathlib
import sys

here = pathlib.Path(__file__).parent
layout = json.loads((here / "layout.json").read_text())


def outside(area, own):
    """Part of a used area that is not covered by the guest's own areas, as (address, text)."""
    start, end = area["start"], area["end"]
    for a, b in own:
        if a <= start < b:
            start = min(b, end)
    return start, end, area["bytes"][start - area["start"]:]


round_no = sys.argv[1]
pairs = [json.loads(line) for line in (here / "raw" / f"round-{round_no}.jsonl").read_text().splitlines()]
print(f"== round {round_no}  {datetime.datetime.now():%Y-%m-%d %H:%M}  {len(pairs)} pairs x {pairs[0]['reps']}")
for p in pairs:
    name = f"{p['first']} > {p['second']}"
    bad = [(a, b, text) for a, b, text in (outside(u, layout.get(p["second"], [])) for u in p["used"]) if b > a]
    if not bad:
        print(f"PASS  {name}")
    for a, b, text in bad:
        print(f"FAIL  {name}  {b - a} bytes outside layout at {a:#x}: {text[:48]!r}")
