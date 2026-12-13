#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
PID_FILE="logs/engine.pid"
PORT="${NSE_PORT:-8000}"
if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "running (pid $(cat "$PID_FILE"))"
  curl -s "http://127.0.0.1:${PORT}/engine/status" || true
  echo
else
  echo "not running"
  exit 1
fi
