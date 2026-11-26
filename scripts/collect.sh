#!/usr/bin/env bash
# Scheduled collection (launchd/cron). Usage: scripts/collect.sh [countries...]   default: us pk
# 1) Apple top charts (free/paid/grossing × overall, Games, 16 game sub-genres) + enrich new apps
# 2) Re-enrich every known app so daily metadata snapshots (rating, version, price) build history
set -euo pipefail
cd "$(dirname "$0")/../services/api"
export PYTHONPATH=.:../collectors:../estimation
PY=../../.venv/bin/python
COUNTRIES=("$@"); [ ${#COUNTRIES[@]} -eq 0 ] && COUNTRIES=(us pk)
echo "=== $(date '+%Y-%m-%d %H:%M:%S') collection start: ${COUNTRIES[*]}"
$PY -m app.cli collect-charts --countries "${COUNTRIES[@]}" 2>&1 | grep -v "INFO httpx"
$PY -m app.cli enrich --all 2>&1 | grep -v "INFO httpx"
echo "=== $(date '+%Y-%m-%d %H:%M:%S') collection done"
