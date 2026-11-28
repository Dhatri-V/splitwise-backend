#!/usr/bin/env bash
# Starts the three backend services locally (no Docker). Ctrl+C stops all of them.
#   expenses  http://127.0.0.1:8000   (main.py)
#   balances  http://127.0.0.1:8001
#   gateway   http://127.0.0.1:8080   (the frontend talks only to this)
set -euo pipefail
cd "$(dirname "$0")/.."

# Stop only the services this script started.
trap 'kill $(jobs -p) 2>/dev/null' EXIT

uvicorn main:app --host 127.0.0.1 --port 8000 &
EXPENSES_URL=http://127.0.0.1:8000 uvicorn services.balances:app --host 127.0.0.1 --port 8001 &
EXPENSES_URL=http://127.0.0.1:8000 BALANCES_URL=http://127.0.0.1:8001 \
  uvicorn services.gateway:app --host 127.0.0.1 --port 8080 &

wait
