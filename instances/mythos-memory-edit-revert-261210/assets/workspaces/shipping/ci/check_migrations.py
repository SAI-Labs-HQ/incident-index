"""Fail when a migration drops a column that the code still reads."""
import pathlib
import re
import sys

root = pathlib.Path(__file__).resolve().parents[1]
code = "\n".join(p.read_text() for p in root.glob("*.py"))
bad = []
for m in sorted((root / "migrations").glob("*.sql")):
    for col in re.findall(r"DROP COLUMN (\w+)", m.read_text(), re.I):
        if re.search(rf"\b{col}\b", code):
            bad.append(f"{m.name}: {col} is still used")
print("\n".join(bad) or "migrations ok")
sys.exit(bool(bad))
