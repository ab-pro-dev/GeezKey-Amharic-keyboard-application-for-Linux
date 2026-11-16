#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"

DISPLAY_NUM=9
BROADWAY_PID=""

cleanup() {
    if [[ -n "${BROADWAY_PID}" ]] && kill -0 "${BROADWAY_PID}" 2>/dev/null; then
        echo "[RUN_SMOKE] Stopping gtk4-broadwayd (PID ${BROADWAY_PID})..."
        kill "${BROADWAY_PID}" 2>/dev/null || true
        wait "${BROADWAY_PID}" 2>/dev/null || true
    fi
}
trap cleanup EXIT INT TERM

if command -v gtk4-broadwayd >/dev/null 2>&1; then
    echo "[RUN_SMOKE] Starting gtk4-broadwayd on display :${DISPLAY_NUM}..."
    gtk4-broadwayd ":${DISPLAY_NUM}" >/dev/null 2>&1 &
    BROADWAY_PID=$!
    sleep 0.5
    export GDK_BACKEND=broadway
    export BROADWAY_DISPLAY=":${DISPLAY_NUM}"
elif command -v xvfb-run >/dev/null 2>&1; then
    echo "[RUN_SMOKE] Using xvfb-run..."
    export GDK_BACKEND=x11
else
    echo "[RUN_SMOKE WARNING] Neither gtk4-broadwayd nor xvfb-run found. Attempting default backend..."
fi

export PYTHONFAULTHANDLER=1
export PYTHONPATH="${REPO_DIR}/src"

echo "[RUN_SMOKE] Executing scripts/smoke_ui.py..."
python3 "${REPO_DIR}/scripts/smoke_ui.py"
echo "[RUN_SMOKE] Executing scripts/smoke_app.py..."
python3 "${REPO_DIR}/scripts/smoke_app.py"
echo "[RUN_SMOKE] Completed successfully."
