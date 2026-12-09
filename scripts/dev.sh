#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

study_python="${STUDY_PYTHON:-.venv/bin/python}"
study_port="${STUDY_WEB_PORT:-3001}"
if [[ ! -x "$study_python" ]]; then
  printf 'Create .venv and install backend/requirements.txt before starting.\n' >&2
  exit 1
fi
export PYTHONPATH=backend
export STUDY_API_ORIGIN="${STUDY_API_ORIGIN:-http://127.0.0.1:7861}"
"$study_python" -m uvicorn study.api:app --host 127.0.0.1 --port 7861 &
api_pid=$!
trap 'kill "$api_pid" 2>/dev/null || true' EXIT
npm --prefix web run dev -- --port "$study_port"
