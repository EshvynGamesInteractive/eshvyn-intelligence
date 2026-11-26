#!/usr/bin/env bash
# Scheduled collection (cron/launchd): scripts/collect.sh us pk in gb
set -euo pipefail
cd "$(dirname "$0")/../services/api"
PYTHONPATH=.:../collectors:../estimation ../../.venv/bin/python -m app.cli collect-charts --countries "${@:-us pk}"
