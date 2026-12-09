#!/usr/bin/env bash
# Native backend (Python 3.9+, SQLite). Usage: scripts/dev-api.sh
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install -r services/api/requirements.txt; }
[ -d node_modules/google-play-scraper ] || npm install
cd services/api
# Auto-reload is opt-in (ESHVYN_RELOAD=1): a reload waits for running collection jobs and pauses the API meanwhile.
RELOAD=""
[ "${ESHVYN_RELOAD:-0}" = "1" ] && RELOAD="--reload --reload-dir . --reload-dir ../collectors --reload-dir ../estimation"
PYTHONPATH=.:../collectors:../estimation:../workers exec ../../.venv/bin/uvicorn app.main:app --host "${ESHVYN_HOST:-0.0.0.0}" --port 8000 $RELOAD
