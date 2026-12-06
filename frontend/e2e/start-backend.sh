#!/usr/bin/env bash
# API + worker for the e2e run. The heuristic provider needs no API key; the worker dies with this script.
set -euo pipefail
cd "$(dirname "$0")/../../backend"
export LLM_PROVIDER="${LLM_PROVIDER:-heuristic}"
.venv/bin/arq app.worker.tasks.WorkerSettings &
WORKER=$!
trap 'kill $WORKER 2>/dev/null || true' EXIT INT TERM
.venv/bin/uvicorn app.main:app --port 8000
