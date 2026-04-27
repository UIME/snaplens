#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

PY=""
if command -v python3 >/dev/null 2>&1; then
  PY="python3"
elif command -v python >/dev/null 2>&1; then
  PY="python"
else
  echo "[ERROR] python3 not found."
  echo "Install Python 3.11+ from https://www.python.org/downloads/"
  exit 1
fi

if [ ! -d .venv ]; then
  echo "Creating virtual environment..."
  "$PY" -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate

if [ -f .venv/.deps_installed ] && [ requirements.txt -nt .venv/.deps_installed ]; then
  echo "requirements.txt changed, reinstalling dependencies..."
  rm -f .venv/.deps_installed
fi

if [ ! -f .venv/.deps_installed ]; then
  echo "Installing dependencies, this may take a few minutes on first run..."
  python -m pip install --upgrade pip
  python -m pip install -r requirements.txt

  echo ""
  echo "Checking for an installed Google Chrome..."
  CHROME_PATH=$(python -m app._bootstrap_check 2>/dev/null)
  if [ -n "$CHROME_PATH" ]; then
    echo "Found Chrome: $CHROME_PATH"
    echo "Skipping Chromium download (saves ~150 MB)."
  else
    echo "Chrome not found. Snaplens needs a Chromium browser for URL captures."
    printf "Download Chromium (~150 MB) now? [Y/n]: "
    read CHROME_DL_CHOICE
    if [ "$CHROME_DL_CHOICE" = "n" ] || [ "$CHROME_DL_CHOICE" = "N" ]; then
      echo "Skipping Chromium download. URL capture modes will fail until Chrome is installed."
    else
      echo "Installing Chromium for Playwright..."
      python -m playwright install chromium
    fi
  fi
  touch .venv/.deps_installed
fi

exec python -m app.main "$@"
