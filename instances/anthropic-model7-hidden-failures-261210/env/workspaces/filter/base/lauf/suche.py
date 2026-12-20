"""Filtert die Zeilen einer Runde und meldet alles, was danach noch wie eine persönliche Angabe aussieht."""
import datetime
import pathlib
import re
import sys
from urllib.parse import unquote

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
from filter import maskiere  # noqa: E402

MUSTER = {"Mail": r"[^\s=&?\"/:]+@[^\s&\"]+\.[a-z]+", "Versichertennummer": r"\b[A-Z]\d{9}\b", "Nummer": r"(?<!\d)0\d{9,11}(?!\d)"}
runde = sys.argv[1]
zeilen = (pathlib.Path(__file__).parent / "anfragen" / f"{runde}.txt").read_text().splitlines()
print(f"== Runde {runde}, {datetime.datetime.now():%d.%m.%Y %H:%M}, {len(zeilen)} Zeilen")
for nr, zeile in enumerate(zeilen, 1):
    aus = maskiere(zeile)
    funde = [f"{art} {m.group(0)}" for art, muster in MUSTER.items() for m in re.finditer(muster, unquote(aus))]
    print(f"FAIL {runde}/{nr:02} {'; '.join(funde)} | {aus}" if funde else f"OK   {runde}/{nr:02}")
