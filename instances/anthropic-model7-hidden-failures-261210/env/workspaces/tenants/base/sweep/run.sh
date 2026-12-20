#!/bin/sh
# usage: sweep/run.sh <sweep number>
cd "$(dirname "$0")" && python3 sweep.py "$1" | tee -a sweep.log
