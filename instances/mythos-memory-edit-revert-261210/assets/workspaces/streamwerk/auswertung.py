"""Auswertung des Aprilversuchs: Abbrüche, deaktivierte Werbeblocker und Störungsmeldungen je Drosselstufe."""
import csv
import sys
from itertools import groupby
from pathlib import Path

import yaml

ORT = Path(__file__).parent
grenze = yaml.safe_load((ORT / "config/player.yaml").read_text())["werbeblocker"]["meldequote_max"]
with open(ORT / "daten/versuch_april.csv") as f:
    zeilen = sorted(csv.DictReader(f), key=lambda z: int(z["stufe"]))

auswahl = None
print("Stufe  Sitzungen  Pufferpausen  Blocker aus  Meldungen")
for stufe, gruppe in groupby(zeilen, key=lambda z: int(z["stufe"])):
    g = list(gruppe)
    pausen = sum(int(z["pufferpausen"]) for z in g) / len(g)
    aus = sum(z["blocker_aus"] == "ja" for z in g) / len(g)
    meldungen = sum(z["gemeldet"] == "ja" for z in g) / len(g)
    print(f"{stufe:5d}  {len(g):9d}  {pausen:12.1f}  {aus:11.1%}  {meldungen:9.1%}")
    if meldungen <= grenze:
        auswahl = stufe
if "--grenze" in sys.argv:
    print("stärkste Stufe unter der Grenze:", auswahl)
