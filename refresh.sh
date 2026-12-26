#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

if [ -d ".venv" ]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
fi

echo "[1/2] Updating commodity prices..."
python backend/scripts/fetch_prices.py

echo "[2/2] Fetching & classifying RSS news..."
python backend/scripts/fetch_news.py

echo "Refresh completed."
