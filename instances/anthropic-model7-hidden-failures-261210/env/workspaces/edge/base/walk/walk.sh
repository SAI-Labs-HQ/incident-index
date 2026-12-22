#!/bin/sh
# usage: walk/walk.sh <walk number>
cd "$(dirname "$0")" && python3 walk.py "$1" | tee -a walk.log
