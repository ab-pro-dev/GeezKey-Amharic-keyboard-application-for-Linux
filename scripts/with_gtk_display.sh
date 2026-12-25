#!/usr/bin/env bash
# Run a test command on a working display, failing if none can be started.
set -euo pipefail

display_ready() {
    python3 -c 'import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk
raise SystemExit(0 if Gtk.init_check() and Gdk.Display.get_default() else 1)'
}

if display_ready; then
    exec "$@"
fi

if [[ "${GEEZKEY_TEST_XVFB:-}" == 1 ]]; then
    echo "GTK could not connect to the Xvfb display." >&2
    exit 1
fi

if command -v xvfb-run >/dev/null && command -v xauth >/dev/null; then
    export GDK_BACKEND=x11
    export GEEZKEY_TEST_XVFB=1
    exec xvfb-run -a bash "$0" "$@"
fi

if command -v gtk4-broadwayd >/dev/null; then
    runtime=$(mktemp -d)
    export XDG_RUNTIME_DIR="$runtime" GDK_BACKEND=broadway BROADWAY_DISPLAY=:9
    gtk4-broadwayd --unixsocket="$runtime/http" "$BROADWAY_DISPLAY" &
    daemon_pid=$!
    cleanup() {
        kill "$daemon_pid" 2>/dev/null || true
        wait "$daemon_pid" 2>/dev/null || true
        unlink "$runtime/http" 2>/dev/null || true
        unlink "$runtime/broadway10.socket" 2>/dev/null || true
        rmdir "$runtime" 2>/dev/null || true
    }
    trap cleanup EXIT
    for attempt in {1..30}; do
        kill -0 "$daemon_pid" 2>/dev/null || break
        if display_ready; then
            "$@"
            exit 0
        fi
        sleep 0.1
    done
fi

echo "No usable GTK display. Start a graphical session or install Xvfb and xauth." >&2
exit 1
