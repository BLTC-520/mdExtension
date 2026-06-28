#!/usr/bin/env bash
# One-shot launcher for the MarkItDown web app:
#   - clones microsoft/markitdown into ./markitdown on first run if missing
#   - creates/uses a local virtualenv (first run installs deps)
#   - loads OPENAI_API_KEY from ../.env or ./.env if present (enables OCR)
#   - starts the Flask server and opens it in your browser
# Press Ctrl+C to stop.
set -euo pipefail

cd "$(dirname "$0")"

VENV=".venv"
PORT="${MARKITDOWN_PORT:-5001}"

# Pick a Python in MarkItDown's supported range (>=3.10,<3.14).
if [ -n "${PYTHON:-}" ]; then
  :
elif [ -x "/opt/homebrew/opt/python@3.12/bin/python3.12" ]; then
  PYTHON="/opt/homebrew/opt/python@3.12/bin/python3.12"
elif command -v python3.12 >/dev/null 2>&1; then
  PYTHON="python3.12"
else
  PYTHON="python3"
fi

if [ ! -d "$VENV" ]; then
  echo "Creating virtual environment in $VENV (using $PYTHON) ..."
  "$PYTHON" -m venv "$VENV"
fi

# shellcheck disable=SC1091
source "$VENV/bin/activate"

# Locate a cloned MarkItDown repo (the prerequisite). Override with
# MARKITDOWN_DIR=/path/to/markitdown if it lives somewhere unusual.
MITPKG=""
for ROOT in "${MARKITDOWN_DIR:-}" "markitdown" "." ".." "../markitdown" "../../markitdown" \
            "$HOME/Documents/markitdown" "$HOME/markitdown"; do
  [ -n "$ROOT" ] || continue
  if [ -f "$ROOT/packages/markitdown/pyproject.toml" ]; then
    MITPKG="$ROOT/packages/markitdown"
    break
  fi
done

# Not found locally — clone microsoft/markitdown into ./markitdown so a fresh
# checkout of this repo works in one shot. Skipped if ./markitdown already
# exists (e.g. a partial clone) so we never clobber it.
if [ -z "$MITPKG" ] && [ ! -e "markitdown" ] && command -v git >/dev/null 2>&1; then
  echo "MarkItDown not found — cloning microsoft/markitdown into ./markitdown ..."
  if git clone --depth 1 https://github.com/microsoft/markitdown.git markitdown \
     && [ -f "markitdown/packages/markitdown/pyproject.toml" ]; then
    MITPKG="markitdown/packages/markitdown"
  fi
fi

if [ -z "$MITPKG" ]; then
  echo
  echo "❌ Could not find or clone a MarkItDown repo." >&2
  echo "   This app plugs into MarkItDown. Clone it yourself:" >&2
  echo >&2
  echo "     git clone https://github.com/microsoft/markitdown.git" >&2
  echo >&2
  echo "   Put it inside this folder (named 'markitdown') or next to it, or set:" >&2
  echo "     MARKITDOWN_DIR=/path/to/markitdown ./run.sh" >&2
  exit 1
fi
echo "Using MarkItDown at: $MITPKG"

echo "Installing dependencies (markitdown[all] + flask + openai) ..."
pip install --quiet --upgrade pip
# Editable install of the user's cloned MarkItDown so format support matches it.
# openai powers the optional vision-OCR fallback in ocr.py.
pip install --quiet -e "${MITPKG}[all]" flask openai

# Load an API key from .env so OCR works without typing it into the UI.
# Checks this folder first, then the MarkItDown repo root. Line format:
#   OPENAI_API_KEY=sk-...
MITROOT="$(cd "$(dirname "$MITPKG")/.." && pwd)"
for envfile in ".env" "$MITROOT/.env"; do
  if [ -f "$envfile" ]; then
    # shellcheck disable=SC2046
    export $(grep -E '^OPENAI_API_KEY=' "$envfile" | xargs) 2>/dev/null || true
  fi
done
if [ -n "${OPENAI_API_KEY:-}" ]; then
  echo "OCR enabled (OPENAI_API_KEY found)."
else
  echo "OCR disabled (no OPENAI_API_KEY). You can still paste a key in the UI."
fi

URL="http://127.0.0.1:${PORT}"

# Start the server in the background, then open the browser once it answers.
export MARKITDOWN_PORT="$PORT"
python app.py &
SERVER_PID=$!
trap 'echo; echo "Stopping server ..."; kill "$SERVER_PID" 2>/dev/null || true' INT TERM EXIT

echo "Waiting for server ..."
for _ in $(seq 1 20); do
  if curl -s -o /dev/null "$URL/"; then break; fi
  sleep 0.5
done

echo "Opening $URL"
if command -v open >/dev/null 2>&1; then
  open "$URL"            # macOS
elif command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$URL"        # Linux
fi

echo
echo "MarkItDown web app is running at $URL"
echo "Press Ctrl+C to stop."
wait "$SERVER_PID"
