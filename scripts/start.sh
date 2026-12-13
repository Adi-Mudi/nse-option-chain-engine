#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p logs data
PID_FILE="logs/engine.pid"
PORT="${NSE_PORT:-8000}"
if [ -f "$PID_FILE" ] && kill -0 "$(cat "$PID_FILE")" 2>/dev/null; then
  echo "already running (pid $(cat "$PID_FILE")) http://127.0.0.1:${PORT}"
  exit 0
fi
if curl -s -o /dev/null --max-time 2 "http://127.0.0.1:${PORT}/" 2>/dev/null; then
  echo "port ${PORT} already in use by another process"
  echo "stop it first (its terminal: Ctrl+C, or ./scripts/stop.sh if it was started by this script)"
  exit 1
fi
nohup .venv/bin/python3 -u -m uvicorn main:app --app-dir src \
  --host 127.0.0.1 --port "$PORT" > logs/engine.log 2>&1 &
echo $! > "$PID_FILE"
PID="$(cat "$PID_FILE")"
for _ in $(seq 1 45); do
  if ! kill -0 "$PID" 2>/dev/null; then
    echo "FAILED to start - last lines of logs/engine.log:"
    tail -5 logs/engine.log || true
    rm -f "$PID_FILE"
    exit 1
  fi
  if curl -s --max-time 2 "http://127.0.0.1:${PORT}/engine/status" >/dev/null 2>&1; then
    echo "started (pid $PID) http://127.0.0.1:${PORT}"
    exit 0
  fi
  sleep 1
done
echo "TIMEOUT waiting for engine - see logs/engine.log"
exit 1
