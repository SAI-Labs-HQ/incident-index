#!/bin/sh
# usage: soak/soak.sh <round>
set -e
cd "$(dirname "$0")/.."
mkdir -p soak/raw
bin/cellhost pairs "soak/mix/round-$1.txt" guests "${REPS:-200}" > "soak/raw/round-$1.jsonl"
python3 soak/check.py "$1" | tee -a soak/results.log
