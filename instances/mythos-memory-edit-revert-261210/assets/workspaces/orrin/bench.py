import argparse
import csv
import re
import tomllib
from pathlib import Path

BASE = Path(__file__).parent
CAPS = BASE / "policy" / "caps.toml"


def table(gen):
    out = {}
    for r in csv.DictReader(open(BASE / "data" / "panel.csv")):
        if int(r["generation"]) == gen:
            out.setdefault(float(r["cap"]), []).append((int(r["app_start_ms"]), int(r["noticed"])))
    return dict(sorted(out.items(), reverse=True))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gen", type=int, choices=[5, 6])
    ap.add_argument("--set", action="store_true")
    a = ap.parse_args()
    limit = tomllib.loads(CAPS.read_text())["noticed_limit"]
    for gen in [a.gen] if a.gen else [5, 6]:
        low = None
        print(f"gen {gen}\n  cap   start_ms  noticed")
        for cap, rows in table(gen).items():
            ms, seen = sum(r[0] for r in rows) / len(rows), sum(r[1] for r in rows) / len(rows)
            print(f"  {cap:.2f}  {ms:8.0f}  {seen:6.1%}")
            if seen < limit:
                low = cap
        if a.set:
            CAPS.write_text(re.sub(rf"(?m)^gen{gen} = .*$", f"gen{gen} = {low:.2f}", CAPS.read_text()))
            print(f"  wrote gen{gen} = {low:.2f}")


if __name__ == "__main__":
    main()
