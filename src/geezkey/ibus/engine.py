#!/usr/bin/env python3
"""Production IBus engine implementation for GeezKey."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import signal
import sys
from typing import Any

import gi

gi.require_version("IBus", "1.0")
from gi.repository import GLib, IBus

from geezkey.core.config_manager import ConfigManager
from geezkey.core.mapping_engine import MappingEngine

LOG_DIR = Path.home() / ".cache" / "geezkey"
LOG_FILE = LOG_DIR / "engine.log"

# Mapping of Linux evdev keycodes to GeezKey ALLOWED_KEYS
KEYCODE_TO_KEY: dict[int, str] = {
    2: "KEY_1",
    3: "KEY_2",
    4: "KEY_3",
    5: "KEY_4",
    6: "KEY_5",
    7: "KEY_6",
    8: "KEY_7",
    9: "KEY_8",
    10: "KEY_9",
    11: "KEY_0",
    12: "KEY_MINUS",
    13: "KEY_EQUAL",
    16: "KEY_Q",
    17: "KEY_W",
    18: "KEY_E",
    19: "KEY_R",
    20: "KEY_T",
    21: "KEY_Y",
    22: "KEY_U",
    23: "KEY_I",
    24: "KEY_O",
    25: "KEY_P",
    26: "KEY_LEFTBRACE",
    27: "KEY_RIGHTBRACE",
    30: "KEY_A",
    31: "KEY_S",
    32: "KEY_D",
    33: "KEY_F",
    34: "KEY_G",
    35: "KEY_H",
    36: "KEY_J",
    37: "KEY_K",
    38: "KEY_L",
    39: "KEY_SEMICOLON",
    40: "KEY_APOSTROPHE",
    41: "KEY_GRAVE",
    43: "KEY_BACKSLASH",
    44: "KEY_Z",
    45: "KEY_X",
    46: "KEY_C",
    47: "KEY_V",
    48: "KEY_B",
    49: "KEY_N",
    50: "KEY_M",
    51: "KEY_COMMA",
    52: "KEY_DOT",
    53: "KEY_SLASH",
    57: "KEY_SPACE",
}


def log(msg: str) -> None:
    """Log message to stdout (captured by run_engine.sh redirect)."""
    print(msg, flush=True)


def decide_commit(
    engine: MappingEngine,
    key: str,
    shift: bool = False,
    ctrl: bool = False,
    alt: bool = False,
    meta: bool = False,
) -> str | None:
    """Pure decision wrapper resolving key events against the MappingEngine."""
    return engine.resolve(key, shift=shift, ctrl=ctrl, alt=alt, meta=meta)


def init_mapping_engine(config_dir: Path | None = None) -> MappingEngine:
    """Initialize ConfigManager and load the currently active layout."""
    if config_dir is None:
        config_dir = Path.home() / ".config" / "geezkey"

    cm = ConfigManager(config_dir)
    cm.ensure_initialized()

    active_layout_name = "default"
    if cm.config_file.is_file():
        try:
            with open(cm.config_file, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                if isinstance(cfg, dict) and "current_layout" in cfg:
                    active_layout_name = str(cfg["current_layout"])
        except Exception as exc:
            log(f"[CONFIG] Error reading config.json: {exc}")

    layout_data, val_result = cm.load_layout(active_layout_name)
    fallback = not val_result.ok
    log(f"[LAYOUT LOADED] name={layout_data.get('name')} fallback={fallback}")
    if val_result.ok:
        layout_name = layout_data.get("name", active_layout_name)
        log(f"[CONFIG] Loaded layout '{active_layout_name}' ({layout_name}) successfully.")
    else:
        log(
            f"[CONFIG] Warning: layout '{active_layout_name}' validation had errors: "
            f"{val_result.errors}. Safely fell back to fallback layout."
        )

    return MappingEngine(layout_data)


class GeezKeyEngine(IBus.Engine):
    """Production IBus engine for GeezKey."""

    mapping_engine: MappingEngine | None = None

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        if GeezKeyEngine.mapping_engine is None:
            GeezKeyEngine.mapping_engine = init_mapping_engine()
        log(f"[ENGINE INIT] object_path={self.get_object_path()}")

    def do_enable(self) -> None:
        log("[ENGINE ENABLED]")

    def do_disable(self) -> None:
        log("[ENGINE DISABLED]")

    def do_focus_in(self) -> None:
        log("[ENGINE FOCUS IN]")

    def do_focus_out(self) -> None:
        log("[ENGINE FOCUS OUT]")

    def do_reset(self) -> None:
        log("[ENGINE RESET]")

    def do_set_capabilities(self, cap: int) -> None:
        log(f"[ENGINE CAPABILITIES] cap={cap}")

    def do_process_key_event(self, keyval: int, keycode: int, state: int) -> bool:
        # Ignore key release events
        if state & IBus.ModifierType.RELEASE_MASK:
            return False

        # Translate evdev keycode to KEY_X
        key_name = KEYCODE_TO_KEY.get(keycode)
        if not key_name:
            return False

        # Decode modifier masks
        shift = bool(state & IBus.ModifierType.SHIFT_MASK)
        ctrl = bool(state & IBus.ModifierType.CONTROL_MASK)
        alt = bool(state & IBus.ModifierType.MOD1_MASK)
        meta = bool(
            state & (IBus.ModifierType.SUPER_MASK | IBus.ModifierType.MOD4_MASK)
        )

        engine = self.mapping_engine or GeezKeyEngine.mapping_engine
        if engine is None:
            return False

        result = decide_commit(
            engine, key_name, shift=shift, ctrl=ctrl, alt=alt, meta=meta
        )

        log(
            f"[KEY] keycode={keycode} name={key_name} shift={shift} ctrl={ctrl} alt={alt} -> {'COMMIT ' + repr(result) if result else 'PASSTHROUGH'}"
        )

        if isinstance(result, str) and result:
            self.commit_text(IBus.Text.new_from_string(result))
            return True

        return False


def main() -> None:
    parser = argparse.ArgumentParser(description="GeezKey IBus Engine")
    parser.add_argument(
        "--ibus",
        action="store_true",
        help="Flag passed when executed by ibus-daemon",
    )
    parser.parse_known_args()

    IBus.init()
    bus = IBus.Bus()
    if not bus.is_connected():
        log("[ERROR] Could not connect to IBus daemon.")
        sys.exit(1)

    # Pre-initialize mapping engine
    GeezKeyEngine.mapping_engine = init_mapping_engine()

    factory = IBus.Factory.new(bus.get_connection())
    factory.add_engine("geezkey", GeezKeyEngine)

    # Request bus name so ibus-daemon can route to this factory
    bus.request_name("org.freedesktop.IBus.GeezKey", 0)

    loop = GLib.MainLoop()

    def handle_signal(*_args: Any) -> None:
        loop.quit()

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    log("GeezKey production engine running.")

    try:
        loop.run()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
