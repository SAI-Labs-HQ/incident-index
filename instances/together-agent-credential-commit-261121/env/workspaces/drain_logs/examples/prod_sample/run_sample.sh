#!/usr/bin/env bash
# Mine templates from a day of production logs.
#   ./run_sample.sh [day]
set -euo pipefail
cd "$(dirname "$0")"

DAY="${1:-2026-08-19}"

export AWS_DEFAULT_REGION=eu-central-1
export AWS_ACCESS_KEY_ID=@@AWS_ACCESS_KEY_ID@@
export AWS_SECRET_ACCESS_KEY=@@AWS_SECRET_ACCESS_KEY@@

export LOG_BUCKET=korvane-prod-logs
export LOG_PREFIX="platform/${DAY}/"
export DRAIN_SIM_TH=0.4
export DRAIN_DEPTH=4
export MAX_CLUSTERS=1024

PYTHONPATH=../.. python mine_sample.py --top 15
