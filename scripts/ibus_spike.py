#!/usr/bin/env python3
"""IBus key event investigation spike for GeezKey."""

import argparse
import signal
import sys

import gi

gi.require_version("IBus", "1.0")
from gi.repository import GLib, IBus


class SpikeEngine(IBus.Engine):
    """Minimal IBus engine logging key event attributes."""

    def do_process_key_event(self, keyval: int, keycode: int, state: int) -> bool:
        key_name = IBus.keyval_name(keyval) or "unknown"
        is_release = bool(state & IBus.ModifierType.RELEASE_MASK)

        active_mods = []
        if state & IBus.ModifierType.SHIFT_MASK:
            active_mods.append("SHIFT")
        if state & IBus.ModifierType.CONTROL_MASK:
            active_mods.append("CTRL")
        if state & IBus.ModifierType.MOD1_MASK:
            active_mods.append("ALT")
        if state & (IBus.ModifierType.SUPER_MASK | IBus.ModifierType.MOD4_MASK):
            active_mods.append("SUPER")
        if is_release:
            active_mods.append("RELEASE")

        mods_str = ", ".join(active_mods) if active_mods else "none"
        event_type = "RELEASE" if is_release else "PRESS"

        print(
            f"[{event_type}] keyval={keyval} ({key_name}) keycode={keycode} "
            f"state={state} (modifiers: {mods_str})"
        )
        sys.stdout.flush()

        # Always return False: pass through untouched so normal typing is preserved
        return False


def main() -> None:
    parser = argparse.ArgumentParser(
        description="GeezKey IBus key event investigation spike"
    )
    parser.add_argument(
        "--ibus",
        action="store_true",
        help="Flag passed when executed by ibus-daemon",
    )
    parser.parse_known_args()

    IBus.init()
    bus = IBus.Bus()
    if not bus.is_connected():
        print("Error: Could not connect to IBus daemon.", file=sys.stderr)
        sys.exit(1)

    factory = IBus.Factory.new(bus.get_connection())
    factory.add_engine("geezkey", SpikeEngine)
    factory.add_engine("geezkeyspike", SpikeEngine)

    # Request bus name so ibus-daemon can route to this factory
    bus.request_name("org.freedesktop.IBus.GeezKey", 0)
    bus.request_name("org.freedesktop.IBus.GeezKeySpike", 0)

    loop = GLib.MainLoop()

    def handle_signal(*_):
        loop.quit()

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    print("GeezKey spike engine running. Press Ctrl+C to stop.")
    sys.stdout.flush()

    try:
        loop.run()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
