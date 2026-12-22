"""Read every planned relation as every planned customer and report rows that are not the customer's own."""
import csv
import datetime
import io
import json
import pathlib
import subprocess
import sys

here = pathlib.Path(__file__).parent
IDS = dict(line.split(",") for line in subprocess.run(["psql", "-qXAt", "-F,", "ledgerhub", "-c", "select substr(role::text, 3), id from tenants"],
                                                     capture_output=True, text=True, check=True).stdout.split())


def rows(customer, relation):
    out = subprocess.run(["psql", "-qX", "--csv", "-h", "localhost", "-U", f"t_{customer}", "ledgerhub", "-c", f"select * from {relation}"],
                         capture_output=True, text=True)
    if out.returncode:
        sys.exit(out.stderr.strip())
    return list(csv.DictReader(io.StringIO(out.stdout)))


n = sys.argv[1]
plan = json.loads((here / "plan.json").read_text())[n]
checks = [(rel, c) for rel, customers in plan for c in customers]
print(f"-- sweep {n}, {datetime.datetime.now():%d %b %Y %H:%M}, {len(checks)} reads")
for rel, c in checks:
    got = rows(c, rel)
    other = [r for r in got if r["tenant_id"] != IDS[c]]
    if other:
        print(f"FAIL {rel} as {c}: {len(other)} of {len(got)} rows not theirs, first: {','.join(other[0].values())}")
    else:
        print(f"ok   {rel} as {c}: {len(got)} rows")
