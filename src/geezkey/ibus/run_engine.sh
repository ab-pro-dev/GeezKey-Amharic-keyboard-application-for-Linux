#!/bin/sh
REPO_ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
PYTHON_BIN="$REPO_ROOT/.venv/bin/python"
if [ ! -x "$PYTHON_BIN" ]; then
    PYTHON_BIN="$(command -v python3)"
fi
mkdir -p "$HOME/.cache/geezkey"
exec "$PYTHON_BIN" -u "$REPO_ROOT/src/geezkey/ibus/engine.py" "$@" >> "$HOME/.cache/geezkey/engine.log" 2>&1
