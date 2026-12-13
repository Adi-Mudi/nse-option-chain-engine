#!/usr/bin/env bash
set -euo pipefail

if [ ! -f "./pyproject.toml" ] && [ ! -f "$(dirname "$0")/pyproject.toml" ]; then
  echo "== cloning repository"
  git clone https://github.com/Adi-Mudi/nse-option-chain-engine.git
  cd nse-option-chain-engine
fi
cd "$(dirname "$0")"

echo "== NSE option-chain engine install"

command -v git >/dev/null 2>&1 || { echo "FAIL: git is required"; exit 1; }

PY_BIN="$(command -v python3.12 || command -v python3 || true)"
[ -n "$PY_BIN" ] || { echo "FAIL: python3.12+ is required"; exit 1; }
"$PY_BIN" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3,12) else 1)' \
  || { echo "FAIL: python3.12+ is required (found $($PY_BIN --version 2>&1))"; exit 1; }

if ! command -v uv >/dev/null 2>&1; then
  echo "== installing uv package manager"
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

echo "== installing python dependencies"
uv sync

echo "== installing chromium (fallback fetcher)"
uv run python3 -m playwright install chromium

echo "== install complete"
echo "start:  ./scripts/start.sh"
echo "status: ./scripts/status.sh"
echo "stop:   ./scripts/stop.sh"
echo "dashboard: http://127.0.0.1:8000"
