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
from geezkey.core.layout_manager import layout_signature, needs_reload
from geezkey.core.layout_v2 import validate_layout_v2
from geezkey.core.mapping_engine import MappingEngine

LOG_DIR = Path.home() / ".cache" / "geezkey"
LOG_FILE = LOG_DIR / "engine.log"
LOG_DIR_MODE = 0o700
LOG_FILE_MODE = 0o600
DEBUG_LOGGING: bool = os.environ.get("GEEZKEY_DEBUG") == "1"

DEFAULT_COMPOSE_TIMEOUT_MS = 2000
MIN_COMPOSE_TIMEOUT_MS = 200
MAX_COMPOSE_TIMEOUT_MS = 5000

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


def log(msg: str) -> None:
    """Log message to stdout (captured by run_engine.sh redirect)."""
    print(msg, flush=True)


def get_compose_timeout_ms(config_file: Path) -> int:
    """Read compose_timeout_ms from preferences in config.json, clamped to [200, 5000].

    Invalid values (strings, negatives, null, booleans, non-numbers) are ignored,
    falling back to DEFAULT_COMPOSE_TIMEOUT_MS (2000).
    """
    if config_file.is_file():
        try:
            with open(config_file, "r", encoding="utf-8") as f:
                cfg = json.load(f)
                if isinstance(cfg, dict):
                    prefs = cfg.get("preferences", {})
                    if isinstance(prefs, dict) and "compose_timeout_ms" in prefs:
                        val = prefs["compose_timeout_ms"]
                        if (
                            isinstance(val, (int, float))
                            and not isinstance(val, bool)
                            and val >= 0
                        ):
                            return int(max(MIN_COMPOSE_TIMEOUT_MS, min(MAX_COMPOSE_TIMEOUT_MS, val)))
        except Exception:
            pass
    return DEFAULT_COMPOSE_TIMEOUT_MS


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
    current_signature: tuple[str, int | None, int | None] | None = None
    _compose_timeout_ms: int = DEFAULT_COMPOSE_TIMEOUT_MS

    def __init__(self, config_dir: Path | None = None, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._timeout_source_id: int | None = None
        self._preedit_visible: bool = False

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

        if GeezKeyEngine.compose_engine is None or config_dir is not None:
            engine = init_mapping_engine(cm.config_dir)
            sig = layout_signature(cm)
            if config_dir is not None:
                self.compose_engine = engine
                self.mapping_engine = engine
                self.current_signature = sig
            else:
                GeezKeyEngine.compose_engine = engine
                GeezKeyEngine.mapping_engine = engine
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
            timeout = get_compose_timeout_ms(cm.config_file)
            self._compose_timeout_ms = timeout
            GeezKeyEngine._compose_timeout_ms = timeout
            if getattr(self, "config_manager", None) is not None:
                self.compose_engine = new_engine
                self.mapping_engine = new_engine
                self.current_signature = new_sig
            else:
                GeezKeyEngine.compose_engine = new_engine
                GeezKeyEngine.mapping_engine = new_engine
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

    def do_process_key_event(self, keyval: int, keycode: int, state: int) -> bool:
        # Ignore key release events
        if state & IBus.ModifierType.RELEASE_MASK:
            return False

        engine = self.compose_engine or GeezKeyEngine.compose_engine
        if engine is None:
            return False

        # Backspace handling: evdev keycode 14 or IBus.KEY_BackSpace
        if keycode == 14 or keyval == getattr(IBus, "KEY_BackSpace", 0xFF08):
            if getattr(engine, "has_pending", False):
                action = engine.on_backspace()
                self._apply_action(action)
                return action.consumed
            return False

        # Escape handling: evdev keycode 1 or IBus.KEY_Escape
        if keycode == 1 or keyval == getattr(IBus, "KEY_Escape", 0xFF1B):
            if getattr(engine, "has_pending", False):
                action = engine.on_escape()
                self._apply_action(action)
                return action.consumed
            return False

        # Translate evdev keycode to KEY_X
        key_name = KEYCODE_TO_KEY.get(keycode)
        if not key_name:
            if getattr(engine, "has_pending", False):
                action = engine.commit_pending()
                self._apply_action(action)
            return False

        # Decode modifier masks
        shift = bool(state & IBus.ModifierType.SHIFT_MASK)
        ctrl = bool(state & IBus.ModifierType.CONTROL_MASK)
        alt = bool(state & IBus.ModifierType.MOD1_MASK)
        meta = bool(
            state & (IBus.ModifierType.SUPER_MASK | IBus.ModifierType.MOD4_MASK)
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
