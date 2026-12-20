#!/bin/sh
# usage: probe/probe.sh <run>
cd "$(dirname "$0")" && python3 probe.py "$1" | tee -a probe.log
