#!/bin/sh
# Aufruf: lauf/lauf.sh <Runde>
cd "$(dirname "$0")/.." && python3 lauf/suche.py "$1" | tee -a lauf/ergebnis.log
