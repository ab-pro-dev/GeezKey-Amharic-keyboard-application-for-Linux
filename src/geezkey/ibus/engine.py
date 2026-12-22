#!/usr/bin/env python3
"""Production IBus engine implementation for GeezKey."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import signal
import sys
from typing import Any

import gi

gi.require_version("IBus", "1.0")
from gi.repository import GLib, IBus

from geezkey.core.config_manager import ConfigManager
from geezkey.core.compose_engine import ComposeAction, ComposeEngine, ComposeMode
from geezkey.core.compose_settings import (
    DEFAULT_COMPOSE_TIMEOUT_MS,
    MAX_COMPOSE_TIMEOUT_MS,
    MIN_COMPOSE_TIMEOUT_MS,
    clamp_timeout,
    read_timeout_ms,
)
from geezkey.core.labialized import effective_chords
from geezkey.core.layout_manager import layout_signature, needs_reload
from geezkey.core.layout_v2 import validate_layout_v2
from geezkey.core.mapping_engine import MappingEngine

LOG_DIR = Path.home() / ".cache" / "geezkey"
LOG_FILE = LOG_DIR / "engine.log"
LOG_DIR_MODE = 0o700
LOG_FILE_MODE = 0o600
DEBUG_LOGGING: bool = os.environ.get("GEEZKEY_DEBUG") == "1"

BUNDLED_V2_LAYOUT_PATH = (
    Path(__file__).resolve().parent.parent / "core" / "data" / "default_layout_v2.json"
)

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

KEY_TO_EVDEV: dict[str, int] = {v: k for k, v in KEYCODE_TO_KEY.items()}

# US-layout keyval names -> Linux evdev keycodes, used to calibrate whether
# IBus delivers raw evdev keycodes (Wayland, offset=0) or X11 keycodes (evdev+8).
KEYVAL_NAME_TO_EVDEV: dict[str, int] = {
    **{chr(c): KEY_TO_EVDEV[f"KEY_{chr(c).upper()}"] for c in range(ord("a"), ord("z") + 1)},
    **{chr(c): KEY_TO_EVDEV[f"KEY_{chr(c)}"] for c in range(ord("A"), ord("Z") + 1)},
    "0": 11,
    "1": 2,
    "2": 3,
    "3": 4,
    "4": 5,
    "5": 6,
    "6": 7,
    "7": 8,
    "8": 9,
    "9": 10,
    "exclam": 2,
    "at": 3,
    "numbersign": 4,
    "dollar": 5,
    "percent": 6,
    "asciicircum": 7,
    "ampersand": 8,
    "asterisk": 9,
    "parenleft": 10,
    "parenright": 11,
    "minus": 12,
    "underscore": 12,
    "equal": 13,
    "plus": 13,
    "bracketleft": 26,
    "braceleft": 26,
    "bracketright": 27,
    "braceright": 27,
    "semicolon": 39,
    "colon": 39,
    "apostrophe": 40,
    "quotedbl": 40,
    "grave": 41,
    "asciitilde": 41,
    "backslash": 43,
    "bar": 43,
    "comma": 51,
    "less": 51,
    "period": 52,
    "greater": 52,
    "slash": 53,
    "question": 53,
    "space": 57,
    "BackSpace": 14,
    "Escape": 1,
}


def log(msg: str) -> None:
    """Log message to stdout (captured by run_engine.sh redirect)."""
    print(msg, flush=True)


def get_compose_timeout_ms(config_file: Path) -> int:
    """Read compose_timeout_ms from preferences in config.json, clamped to [200, 5000]."""
    return read_timeout_ms(config_file)


def get_labialized_shortcuts_pref(config_file: Path) -> bool:
    """Read labialized_shortcuts from preferences in config.json, default True."""
    if not config_file.is_file():
        return True
    try:
        with open(config_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                prefs = data.get("preferences", {})
                if isinstance(prefs, dict):
                    return bool(prefs.get("labialized_shortcuts", True))
    except Exception:
        pass
    return True


def decide_commit(
    engine: MappingEngine | ComposeEngine | Any,
    key: str,
    shift: bool = False,
    ctrl: bool = False,
    alt: bool = False,
    meta: bool = False,
) -> str | None:
    """Pure decision wrapper resolving key events against the engine."""
    if hasattr(engine, "resolve"):
        return engine.resolve(key, shift=shift, ctrl=ctrl, alt=alt, meta=meta)
    return None


def init_mapping_engine(config_dir: Path | None = None) -> ComposeEngine:
    """Initialize ConfigManager and load the currently active layout into a ComposeEngine."""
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

    layout_data: dict[str, Any]
    val_result: Any
    if active_layout_name == "default":
        default_file = cm.layouts_dir / "default.json"
        is_placeholder = False
        if default_file.is_file():
            try:
                with open(default_file, "r", encoding="utf-8") as df:
                    d = json.load(df)
                    if isinstance(d, dict) and d.get("name") == "Default (placeholder)":
                        is_placeholder = True
            except Exception:
                is_placeholder = True
        else:
            is_placeholder = True

        if is_placeholder and BUNDLED_V2_LAYOUT_PATH.is_file():
            try:
                with open(BUNDLED_V2_LAYOUT_PATH, "r", encoding="utf-8") as vf:
                    layout_data = json.load(vf)
                val_result = validate_layout_v2(layout_data)
            except Exception:
                layout_data, val_result = cm.load_layout("default")
        else:
            layout_data, val_result = cm.load_layout("default")
    else:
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

    return ComposeEngine(layout_data)


class GeezKeyEngine(IBus.Engine):
    """Production IBus engine for GeezKey."""

    config_manager: ConfigManager | None = None
    compose_engine: ComposeEngine | None = None
    mapping_engine: ComposeEngine | MappingEngine | None = None
    layout_data: dict[str, Any] | None = None
    current_signature: tuple[str, int | None, int | None] | None = None
    _compose_timeout_ms: int = DEFAULT_COMPOSE_TIMEOUT_MS
    _labialized_shortcuts: bool = True

    def __init__(self, config_dir: Path | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._timeout_source_id: int | None = None
        self._keycode_offset: int | None = None
        self._preedit_visible: bool = False
        self._consume_backspace_release: bool = False
        self.layout_data: dict[str, Any] | None = None

        if config_dir is not None:
            self.config_manager = ConfigManager(config_dir)
            self.config_manager.ensure_initialized()

        cm = getattr(self, "config_manager", None) or GeezKeyEngine.config_manager
        if cm is None:
            cm = ConfigManager(Path.home() / ".config" / "geezkey")
            cm.ensure_initialized()
            GeezKeyEngine.config_manager = cm

        timeout = get_compose_timeout_ms(cm.config_file)
        self._compose_timeout_ms = timeout
        GeezKeyEngine._compose_timeout_ms = timeout

        shortcuts_pref = get_labialized_shortcuts_pref(cm.config_file)
        self._labialized_shortcuts = shortcuts_pref
        GeezKeyEngine._labialized_shortcuts = shortcuts_pref

        if GeezKeyEngine.compose_engine is None or config_dir is not None:
            engine = init_mapping_engine(cm.config_dir)
            sig = layout_signature(cm)
            l_data = getattr(engine, "layout", None)
            if config_dir is not None:
                self.compose_engine = engine
                self.mapping_engine = engine
                self.layout_data = l_data
                self.current_signature = sig
            else:
                GeezKeyEngine.compose_engine = engine
                GeezKeyEngine.mapping_engine = engine
                GeezKeyEngine.layout_data = l_data
                GeezKeyEngine.current_signature = sig

        log(f"[ENGINE INIT] object_path={self.get_object_path()}")

    def _cancel_timer(self) -> None:
        if self._timeout_source_id is not None:
            try:
                GLib.source_remove(self._timeout_source_id)
            except Exception:
                pass
            self._timeout_source_id = None

    def _restart_timer(self) -> None:
        self._cancel_timer()
        try:
            self._timeout_source_id = GLib.timeout_add(
                self._compose_timeout_ms, self._on_timeout_cb
            )
        except Exception:
            self._timeout_source_id = None

    def _on_timeout_cb(self) -> bool:
        self._timeout_source_id = None
        engine = self.compose_engine or GeezKeyEngine.compose_engine
        if engine is not None and getattr(engine, "has_pending", False):
            action = engine.on_timeout()
            self._apply_action(action)
        return False

    def _apply_action(self, action: ComposeAction) -> None:
        if action.commit_text:
            try:
                self.commit_text(IBus.Text.new_from_string(action.commit_text))
            except Exception:
                pass

        if action.preedit_text:
            try:
                self.update_preedit_text(
                    IBus.Text.new_from_string(action.preedit_text),
                    len(action.preedit_text),
                    True,
                )
                self._preedit_visible = True
            except Exception:
                pass
        elif self._preedit_visible or action.commit_text is not None:
            try:
                self.hide_preedit_text()
            except Exception:
                pass
            self._preedit_visible = False

        if action.restart_timer:
            self._restart_timer()
        elif action.stop_timer:
            self._cancel_timer()

    def _commit_and_clear_pending(self) -> None:
        self._cancel_timer()
        self._consume_backspace_release = False
        engine = self.compose_engine or GeezKeyEngine.compose_engine
        if engine is not None and getattr(engine, "has_pending", False):
            action = engine.commit_pending()
            self._apply_action(action)
        elif self._preedit_visible:
            try:
                self.hide_preedit_text()
            except Exception:
                pass
            self._preedit_visible = False

    def maybe_reload_layout(self) -> None:
        """Check layout signature and reload mapping engine if layout changed."""
        cm = getattr(self, "config_manager", None) or GeezKeyEngine.config_manager
        if cm is None:
            cm = ConfigManager(Path.home() / ".config" / "geezkey")
            cm.ensure_initialized()
            GeezKeyEngine.config_manager = cm

        # Refresh preferences (timeout and labialized shortcuts) on focus / enable
        try:
            timeout = get_compose_timeout_ms(cm.config_file)
            self._compose_timeout_ms = timeout
            GeezKeyEngine._compose_timeout_ms = timeout
            shortcuts_pref = get_labialized_shortcuts_pref(cm.config_file)
            self._labialized_shortcuts = shortcuts_pref
            GeezKeyEngine._labialized_shortcuts = shortcuts_pref
        except Exception:
            pass

        new_sig = layout_signature(cm)
        old_sig = getattr(self, "current_signature", None) or GeezKeyEngine.current_signature

        if old_sig is None:
            if hasattr(self, "current_signature") and self.current_signature is not None:
                self.current_signature = new_sig
            else:
                GeezKeyEngine.current_signature = new_sig
            return

        if not needs_reload(old_sig, new_sig):
            return

        old_layout_name = old_sig[0] if old_sig else "unknown"
        new_layout_name = new_sig[0] if new_sig else "unknown"

        try:
            new_engine = init_mapping_engine(cm.config_dir)
            l_data = getattr(new_engine, "layout", None)
            if getattr(self, "config_manager", None) is not None:
                self.compose_engine = new_engine
                self.mapping_engine = new_engine
                self.layout_data = l_data
                self.current_signature = new_sig
            else:
                GeezKeyEngine.compose_engine = new_engine
                GeezKeyEngine.mapping_engine = new_engine
                GeezKeyEngine.layout_data = l_data
                GeezKeyEngine.current_signature = new_sig
            log(
                f"[LAYOUT RELOAD] Reloaded layout: old='{old_layout_name}' -> new='{new_layout_name}'"
            )
        except Exception as exc:
            log(f"[LAYOUT RELOAD ERROR] Failed to reload layout: {exc}")

    def do_enable(self) -> None:
        log("[ENGINE ENABLED]")
        self.maybe_reload_layout()
        try:
            IBus.Engine.do_enable(self)
        except (AttributeError, TypeError):
            pass

    def do_disable(self) -> None:
        log("[ENGINE DISABLED]")
        self._commit_and_clear_pending()
        try:
            IBus.Engine.do_disable(self)
        except (AttributeError, TypeError):
            pass

    def do_focus_in(self) -> None:
        log("[ENGINE FOCUS IN]")
        self.maybe_reload_layout()
        try:
            IBus.Engine.do_focus_in(self)
        except (AttributeError, TypeError):
            pass

    def do_focus_out(self) -> None:
        log("[ENGINE FOCUS OUT]")
        self._commit_and_clear_pending()
        try:
            IBus.Engine.do_focus_out(self)
        except (AttributeError, TypeError):
            pass

    def do_reset(self) -> None:
        log("[ENGINE RESET]")
        self._commit_and_clear_pending()
        try:
            IBus.Engine.do_reset(self)
        except (AttributeError, TypeError):
            pass

    def do_set_capabilities(self, cap: int) -> None:
        log(f"[ENGINE CAPABILITIES] cap={cap}")
        try:
            IBus.Engine.do_set_capabilities(self, cap)
        except (AttributeError, TypeError):
            pass

    def _resolve_evdev_and_key_name(self, keyval: int, keycode: int) -> tuple[int, str | None]:
        """Translate IBus (keyval, keycode) into (evdev_keycode, KEY_X).

        Wayland sends raw Linux evdev keycodes (offset=0); X11 sends evdev+8.
        Calibrates the offset from known keyval/keycode pairs and falls back to
        IBus.keyval_name only when the calibrated evdev keycode is unknown.
        """
        val_name = IBus.keyval_name(keyval) if keyval > 0 else None
        expected_evdev = KEYVAL_NAME_TO_EVDEV.get(val_name) if val_name else None

        if expected_evdev is not None:
            if keycode == expected_evdev:
                self._keycode_offset = 0
            elif keycode == expected_evdev + 8:
                self._keycode_offset = 8

        offset = getattr(self, "_keycode_offset", None)
        if offset is None:
            # High X11 keycodes (>57, e.g. Space=65, Slash=61, M=58) unambiguously imply +8
            if keycode > 57 and (keycode - 8) in KEYCODE_TO_KEY:
                offset = 8
            else:
                offset = 0

        evdev_code = keycode - offset
        key_name = KEYCODE_TO_KEY.get(evdev_code)

        if not key_name and val_name:
            if len(val_name) == 1 and val_name.isascii() and val_name.isalpha():
                key_name = f"KEY_{val_name.upper()}"
            elif val_name.upper().startswith("KEY_"):
                key_name = val_name.upper()

        return evdev_code, key_name

    def do_process_key_event(self, keyval: int, keycode: int, state: int) -> bool:
        engine = self.compose_engine or GeezKeyEngine.compose_engine
        if engine is None:
            return False

        evdev_code, key_name = self._resolve_evdev_and_key_name(keyval, keycode)
        is_backspace = evdev_code == 14 or keyval == getattr(IBus, "KEY_BackSpace", 0xFF08)

        # Ignore key release events, except Backspace release when its press was consumed
        if state & IBus.ModifierType.RELEASE_MASK:
            if is_backspace and getattr(self, "_consume_backspace_release", False):
                self._consume_backspace_release = False
                return True
            return False

        # Backspace handling: evdev keycode 14 or IBus.KEY_BackSpace
        if is_backspace:
            if getattr(engine, "has_pending", False):
                action = engine.on_backspace()
                self._apply_action(action)
                self._consume_backspace_release = bool(action.consumed)
                return action.consumed
            self._consume_backspace_release = False
            return False

        # Escape handling: evdev keycode 1 or IBus.KEY_Escape
        if evdev_code == 1 or keyval == getattr(IBus, "KEY_Escape", 0xFF1B):
            if getattr(engine, "has_pending", False):
                action = engine.on_escape()
                self._apply_action(action)
                return action.consumed
            return False

        # Mask out Caps Lock (LOCK_MASK) and Num Lock (MOD2_MASK) bits first
        clean_state = state & ~(
            IBus.ModifierType.LOCK_MASK | IBus.ModifierType.MOD2_MASK
        )

        # Check labialized letter shortcuts (Ctrl+Shift+<key> / Ctrl+Shift+Alt+<key>)
        shortcuts_enabled = getattr(self, "_labialized_shortcuts", True)
        if shortcuts_enabled:
            ctrl_held = bool(clean_state & IBus.ModifierType.CONTROL_MASK)
            shift_held = bool(clean_state & IBus.ModifierType.SHIFT_MASK)
            alt_held = bool(clean_state & IBus.ModifierType.MOD1_MASK)
            super_meta_hyper = bool(
                clean_state
                & (
                    getattr(IBus.ModifierType, "SUPER_MASK", 1 << 26)
                    | getattr(IBus.ModifierType, "MOD4_MASK", 1 << 6)
                    | getattr(IBus.ModifierType, "META_MASK", 1 << 28)
                    | getattr(IBus.ModifierType, "HYPER_MASK", 1 << 27)
                )
            )

            if ctrl_held and shift_held and not super_meta_hyper:
                if not key_name:
                    if getattr(engine, "has_pending", False):
                        action = engine.commit_pending()
                        self._apply_action(action)
                    return False

                prefix = "ctrl+shift+alt+" if alt_held else "ctrl+shift+"
                chord = f"{prefix}{key_name}"
                layout = (
                    getattr(engine, "layout", None)
                    or getattr(self, "layout_data", None)
                    or GeezKeyEngine.layout_data
                )
                chords_table = effective_chords(layout)
                if chord in chords_table:
                    # First finish any pending consonant exactly as wait-time timeout does
                    if getattr(engine, "has_pending", False):
                        action = engine.on_timeout()
                        self._apply_action(action)
                    self._cancel_timer()
                    # Commit the value and consume the event
                    val = chords_table[chord]
                    try:
                        self.commit_text(IBus.Text.new_from_string(val))
                    except Exception:
                        pass
                    return True
                else:
                    # Chord not in table: do NOT consume event (pass it through unchanged)
                    if getattr(engine, "has_pending", False):
                        action = engine.commit_pending()
                        self._apply_action(action)
                    return False

        if not key_name:
            if getattr(engine, "has_pending", False):
                action = engine.commit_pending()
                self._apply_action(action)
            return False

        # Decode modifier masks
        shift = bool(clean_state & IBus.ModifierType.SHIFT_MASK)
        ctrl = bool(clean_state & IBus.ModifierType.CONTROL_MASK)
        alt = bool(clean_state & IBus.ModifierType.MOD1_MASK)
        meta = bool(
            clean_state
            & (IBus.ModifierType.SUPER_MASK | IBus.ModifierType.MOD4_MASK)
        )

        if hasattr(engine, "process_key"):
            action = engine.process_key(
                key_name, shift=shift, ctrl=ctrl, alt=alt, meta=meta
            )
        else:
            res = decide_commit(engine, key_name, shift=shift, ctrl=ctrl, alt=alt, meta=meta)
            action = ComposeAction(commit_text=res, consumed=bool(res))

        if DEBUG_LOGGING:
            outcome = (
                f"COMMIT {repr(action.commit_text)}"
                if action.commit_text
                else (
                    f"PREEDIT {repr(action.preedit_text)}"
                    if action.preedit_text
                    else "PASSTHROUGH"
                )
            )
            log(
                f"[KEY] keycode={keycode} name={key_name} shift={shift} ctrl={ctrl} alt={alt} -> {outcome}"
            )

        self._apply_action(action)
        return action.consumed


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
    cm = ConfigManager(Path.home() / ".config" / "geezkey")
    cm.ensure_initialized()
    engine = init_mapping_engine(cm.config_dir)
    GeezKeyEngine.config_manager = cm
    GeezKeyEngine.compose_engine = engine
    GeezKeyEngine.mapping_engine = engine
    GeezKeyEngine.current_signature = layout_signature(cm)
    GeezKeyEngine._compose_timeout_ms = get_compose_timeout_ms(cm.config_file)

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


MAX_LOG_SIZE = 1024 * 1024  # 1 MB


def get_engine_cache_dir() -> Path:
    """Return the engine cache directory (~/.cache/geezkey)."""
    return Path.home() / ".cache" / "geezkey"


def rotate_log_if_needed(log_file: Path, max_size: int = MAX_LOG_SIZE) -> bool:
    """Rotate log_file to log_file.1 if larger than max_size.

    Returns True if rotated, False otherwise. Never raises.
    Ensures rotated file retains 0o600 permissions.
    """
    try:
        if log_file.is_file() and log_file.stat().st_size > max_size:
            rotated = log_file.with_name(log_file.name + ".1")
            log_file.replace(rotated)
            try:
                rotated.chmod(LOG_FILE_MODE)
            except OSError:
                pass
            return True
    except OSError:
        pass
    return False


def setup_engine_logging(
    cache_dir: Path | None = None,
    redirect_stdio: bool = True,
) -> bool:
    """Configure stdout and stderr logging to engine.log in append mode.

    Creates directory with mode 0o700 if needed, rotates engine.log to engine.log.1
    if > 1 MB at startup (replacing any older one), and appends stdout/stderr to
    engine.log with mode 0o600. If directory is not writable, continues without
    file logging and never crashes. Returns True if file logging succeeded, False otherwise.
    """
    try:
        log_dir = cache_dir if cache_dir is not None else get_engine_cache_dir()
        if not log_dir.exists():
            log_dir.mkdir(parents=True, exist_ok=True, mode=LOG_DIR_MODE)
            try:
                log_dir.chmod(LOG_DIR_MODE)
            except OSError:
                pass

        log_file = log_dir / "engine.log"

        rotate_log_if_needed(log_file)

        raw_fd = os.open(
            log_file,
            os.O_CREAT | os.O_WRONLY | os.O_APPEND,
            LOG_FILE_MODE,
        )
        try:
            os.chmod(log_file, LOG_FILE_MODE)
        except OSError:
            pass

        f = open(raw_fd, "a", encoding="utf-8", buffering=1)
        if redirect_stdio:
            os.dup2(f.fileno(), sys.stdout.fileno())
            os.dup2(f.fileno(), sys.stderr.fileno())
            sys.stdout = f
            sys.stderr = f
        return True
    except Exception as exc:
        print(
            f"[ENGINE LAUNCHER] Cache directory logging unavailable, continuing without file log: {exc}",
            file=sys.stderr,
        )
        return False


def run() -> None:
    """Console script entry point for geezkey-engine launcher.

    Ensures ~/.cache/geezkey exists, rotates engine.log if > 1 MB,
    appends stdout and stderr to engine.log, and starts the IBus engine main loop.
    Never crashes if cache directory is not writable.
    """
    setup_engine_logging()
    main()


if __name__ == "__main__":
    main()
