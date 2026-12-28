#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
VENV_PY="$ROOT_DIR/.venv/bin/python"
LOG_DIR="$ROOT_DIR/backend/logs"
LOCK_DIR="/tmp/geofinance_refresh.lock"

mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/refresh.log"

if ! mkdir "$LOCK_DIR" 2>/dev/null; then
  echo "[$(date -u '+%Y-%m-%d %H:%M:%S UTC')] SKIP: refresh already running" >> "$LOG_FILE"
  exit 0
fi
trap 'rmdir "$LOCK_DIR" 2>/dev/null || true' EXIT

PY_BIN="python3"
if [ -x "$VENV_PY" ]; then
  PY_BIN="$VENV_PY"
fi

{
  echo "=== [$(date -u '+%Y-%m-%d %H:%M:%S UTC')] START refresh_all ==="
  "$PY_BIN" "$ROOT_DIR/backend/scripts/fetch_prices.py"
  "$PY_BIN" "$ROOT_DIR/backend/scripts/fetch_intraday.py"
  if [ -f "$ROOT_DIR/backend/scripts/fetch_news.py" ]; then
    "$PY_BIN" "$ROOT_DIR/backend/scripts/fetch_news.py"
  fi
  echo "=== [$(date -u '+%Y-%m-%d %H:%M:%S UTC')] DONE refresh_all ==="
} >> "$LOG_FILE" 2>&1
