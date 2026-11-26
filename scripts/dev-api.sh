#!/usr/bin/env bash
# Native backend (Python 3.9+, SQLite). Usage: scripts/dev-api.sh
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install -r services/api/requirements.txt; }
[ -d node_modules/google-play-scraper ] || npm install
cd services/api
PYTHONPATH=.:../collectors:../estimation exec ../../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir . --reload-dir ../collectors
