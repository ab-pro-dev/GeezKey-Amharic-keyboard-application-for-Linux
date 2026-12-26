import pytest

from geezkey.core.mapping_engine import MappingEngine
from geezkey.ibus.engine import decide_commit

SAMPLE_LAYOUT = {
    "schema_version": 1,
    "name": "Sample Layout",
    "layers": {
        "base": {
            "KEY_A": "ሀ",
            "KEY_B": "ለ",
        },
        "shift": {
            "KEY_B": "ሉ",
        },
    },
}


@pytest.fixture
def sample_engine() -> MappingEngine:
    return MappingEngine(SAMPLE_LAYOUT)


def test_decide_commit_known_base_mapping(sample_engine: MappingEngine):
    result = decide_commit(
        sample_engine, "KEY_A", shift=False, ctrl=False, alt=False, meta=False
    )
    assert result == "ሀ"


def test_decide_commit_known_shift_mapping(sample_engine: MappingEngine):
    result = decide_commit(
        sample_engine, "KEY_B", shift=True, ctrl=False, alt=False, meta=False
    )
    assert result == "ሉ"


def test_decide_commit_ctrl_held_returns_none(sample_engine: MappingEngine):
    result = decide_commit(
        sample_engine, "KEY_A", shift=False, ctrl=True, alt=False, meta=False
    )
    assert result is None


def test_decide_commit_alt_or_meta_held_returns_none(sample_engine: MappingEngine):
    assert (
        decide_commit(
            sample_engine, "KEY_A", shift=False, ctrl=False, alt=True, meta=False
        )
        is None
    )
    assert (
        decide_commit(
            sample_engine, "KEY_A", shift=False, ctrl=False, alt=False, meta=True
        )
        is None
    )


def test_decide_commit_unknown_key_returns_none(sample_engine: MappingEngine):
    result = decide_commit(
        sample_engine, "KEY_Z", shift=False, ctrl=False, alt=False, meta=False
    )
    assert result is None


def test_decide_commit_invalid_key_returns_none(sample_engine: MappingEngine):
    result = decide_commit(
        sample_engine, "NOT_A_KEY", shift=False, ctrl=False, alt=False, meta=False
    )
    assert result is None


def test_engine_reloads_on_focus_in_when_layout_changes(tmp_path):
    from pathlib import Path
    from geezkey.core.config_manager import ConfigManager
    from geezkey.core.layout_manager import set_active_layout
    from geezkey.ibus.engine import GeezKeyEngine

    p = Path(tmp_path)
    cm = ConfigManager(p)
    cm.ensure_initialized()

    engine = GeezKeyEngine(config_dir=p)
    assert engine.current_signature is not None
    assert engine.current_signature[0] == "default"

    # Create and activate custom layout
    cm.save_layout(
        "custom",
        {
            "schema_version": 1,
            "name": "Custom",
            "layers": {"base": {"KEY_A": "ሀ"}, "shift": {}},
        },
    )
    set_active_layout(cm, "custom")

    # Trigger focus_in
    engine.do_focus_in()
    assert engine.current_signature[0] == "custom"


def test_engine_reload_failure_retains_previous_engine(tmp_path):
    from pathlib import Path
    from unittest.mock import patch
    from geezkey.core.config_manager import ConfigManager
    from geezkey.ibus.engine import GeezKeyEngine

    p = Path(tmp_path)
    cm = ConfigManager(p)
    cm.ensure_initialized()

    engine = GeezKeyEngine(config_dir=p)
    old_mapping = engine.mapping_engine

    with patch("geezkey.ibus.engine.init_mapping_engine", side_effect=RuntimeError("disk error")):
        (cm.layouts_dir / "default.json").touch()
        engine.do_enable()
        # Old mapping engine kept, no exception raised
        assert engine.mapping_engine is old_mapping


def test_setup_engine_logging_creates_and_logs(tmp_path):
    from geezkey.ibus.engine import setup_engine_logging

    cache_dir = tmp_path / "cache" / "geezkey"
    ok = setup_engine_logging(cache_dir=cache_dir, redirect_stdio=False)
    assert ok is True

    log_file = cache_dir / "engine.log"
    assert log_file.is_file()


def test_setup_engine_logging_rotates_over_1mb(tmp_path):
    from geezkey.ibus.engine import setup_engine_logging

    cache_dir = tmp_path / "cache" / "geezkey"
    cache_dir.mkdir(parents=True)
    log_file = cache_dir / "engine.log"
    old_rotated = cache_dir / "engine.log.1"

    # Pre-populate older rotated file
    old_rotated.write_text("old rotated content", encoding="utf-8")

    # Create engine.log larger than 1 MB (1024 * 1024 + 10 bytes)
    log_file.write_bytes(b"X" * (1024 * 1024 + 10))

    ok = setup_engine_logging(cache_dir=cache_dir, redirect_stdio=False)
    assert ok is True

    # Older engine.log.1 replaced with the large log
    assert old_rotated.is_file()
    assert old_rotated.stat().st_size == (1024 * 1024 + 10)

    # Fresh engine.log created
    assert log_file.is_file()
    assert log_file.stat().st_size == 0


def test_setup_engine_logging_unwritable_cache_dir_never_crashes(tmp_path):
    from geezkey.ibus.engine import setup_engine_logging

    unwritable = tmp_path / "readonly_cache"
    unwritable.mkdir()
    unwritable.chmod(0o555)

    try:
        ok = setup_engine_logging(cache_dir=unwritable, redirect_stdio=False)
        assert ok is False
    finally:
        unwritable.chmod(0o755)


def test_setup_engine_logging_monkeypatched_home_never_touches_real_cache(tmp_path, monkeypatch):
    from pathlib import Path
    from geezkey.ibus.engine import setup_engine_logging

    fake_home = tmp_path / "fake_home"
    fake_home.mkdir()
    monkeypatch.setattr(Path, "home", lambda: fake_home)

    ok = setup_engine_logging(redirect_stdio=False)
    assert ok is True
    fake_cache_log = fake_home / ".cache" / "geezkey" / "engine.log"
    assert fake_cache_log.is_file()


def test_setup_engine_logging_redirects_in_subprocess(tmp_path):
    import subprocess
    import sys

    code = """
import sys
from pathlib import Path
from geezkey.ibus.engine import setup_engine_logging

cache_dir = Path(sys.argv[1])
setup_engine_logging(cache_dir=cache_dir, redirect_stdio=True)
print("logged to engine.log from stdout", flush=True)
print("logged to engine.log from stderr", file=sys.stderr, flush=True)
"""
    cache_dir = tmp_path / "subp_cache"
    res = subprocess.run([sys.executable, "-c", code, str(cache_dir)], capture_output=True, text=True)
    assert res.returncode == 0

    log_file = cache_dir / "engine.log"
    assert log_file.is_file()
    content = log_file.read_text(encoding="utf-8")
    assert "logged to engine.log from stdout" in content
    assert "logged to engine.log from stderr" in content


def test_keystroke_not_logged_when_debug_unset(tmp_path, monkeypatch):
    from geezkey.ibus.engine import GeezKeyEngine

    monkeypatch.delenv("GEEZKEY_DEBUG", raising=False)
    monkeypatch.setattr("geezkey.ibus.engine.DEBUG_LOGGING", False)

    logged_lines: list[str] = []
    monkeypatch.setattr("geezkey.ibus.engine.log", lambda msg: logged_lines.append(msg))

    engine = GeezKeyEngine(config_dir=tmp_path)
    engine.commit_text = lambda _text: None

    # Keycode 30 is KEY_A, keycode 2 is KEY_1
    engine.do_process_key_event(0, 30, 0)
    engine.do_process_key_event(0, 2, 0)

    # Absolutely no per-key logs containing key name or keycode
    key_lines = [l for l in logged_lines if "KEY_" in l or "keycode=" in l or "[KEY]" in l]
    assert len(key_lines) == 0


def test_keystroke_logged_when_geezkey_debug_set(tmp_path, monkeypatch):
    from geezkey.ibus.engine import GeezKeyEngine

    monkeypatch.setenv("GEEZKEY_DEBUG", "1")
    monkeypatch.setattr("geezkey.ibus.engine.DEBUG_LOGGING", True)

    logged_lines: list[str] = []
    monkeypatch.setattr("geezkey.ibus.engine.log", lambda msg: logged_lines.append(msg))

    engine = GeezKeyEngine(config_dir=tmp_path)
    engine.commit_text = lambda _text: None

    engine.do_process_key_event(0, 30, 0)

    key_lines = [l for l in logged_lines if "[KEY]" in l and "keycode=30" in l and "KEY_A" in l]
    assert len(key_lines) == 1


def test_lifecycle_events_logged_by_default(tmp_path, monkeypatch):
    from geezkey.ibus.engine import GeezKeyEngine

    monkeypatch.delenv("GEEZKEY_DEBUG", raising=False)
    monkeypatch.setattr("geezkey.ibus.engine.DEBUG_LOGGING", False)

    logged_lines: list[str] = []
    monkeypatch.setattr("geezkey.ibus.engine.log", lambda msg: logged_lines.append(msg))

    engine = GeezKeyEngine(config_dir=tmp_path)
    engine.do_enable()
    engine.do_focus_in()
    engine.do_focus_out()
    engine.do_disable()
    engine.do_reset()
    engine.do_set_capabilities(1)

    assert any("[ENGINE ENABLED]" in l for l in logged_lines)
    assert any("[ENGINE FOCUS IN]" in l for l in logged_lines)
    assert any("[ENGINE FOCUS OUT]" in l for l in logged_lines)
    assert any("[ENGINE DISABLED]" in l for l in logged_lines)
    assert any("[ENGINE RESET]" in l for l in logged_lines)
    assert any("[ENGINE CAPABILITIES]" in l for l in logged_lines)
    # Lifecycle events must not include keystrokes
    assert not any("[KEY]" in l for l in logged_lines)


def test_engine_log_file_and_rotated_mode_0600(tmp_path):
    from geezkey.ibus.engine import setup_engine_logging

    cache_dir = tmp_path / "cache" / "geezkey"
    ok = setup_engine_logging(cache_dir=cache_dir, redirect_stdio=False)
    assert ok is True

    # Check directory mode is 0o700
    assert cache_dir.stat().st_mode & 0o777 == 0o700

    log_file = cache_dir / "engine.log"
    assert log_file.is_file()
    assert log_file.stat().st_mode & 0o777 == 0o600

    # Fill log file over 1 MB and rotate
    log_file.write_bytes(b"A" * (1024 * 1024 + 10))
    ok_rotate = setup_engine_logging(cache_dir=cache_dir, redirect_stdio=False)
    assert ok_rotate is True

    rotated_file = cache_dir / "engine.log.1"
    assert rotated_file.is_file()
    assert rotated_file.stat().st_mode & 0o777 == 0o600
    assert log_file.stat().st_mode & 0o777 == 0o600


def test_get_compose_timeout_ms(tmp_path):
    import json
    from geezkey.ibus.engine import get_compose_timeout_ms

    cfg_file = tmp_path / "config.json"
    # 1. Missing file -> default 1500
    assert get_compose_timeout_ms(cfg_file) == 1500

    # 2. Config with valid custom timeout
    cfg_file.write_text(json.dumps({"preferences": {"compose_timeout_ms": 2500}}))
    assert get_compose_timeout_ms(cfg_file) == 2500

    # 3. Clamped minimum (below 200 -> 200)
    cfg_file.write_text(json.dumps({"preferences": {"compose_timeout_ms": 50}}))
    assert get_compose_timeout_ms(cfg_file) == 200

    # 4. Clamped maximum (above 5000 -> 5000)
    cfg_file.write_text(json.dumps({"preferences": {"compose_timeout_ms": 9000}}))
    assert get_compose_timeout_ms(cfg_file) == 5000

    # 5. Invalid values ignored -> default 1500
    cfg_file.write_text(json.dumps({"preferences": {"compose_timeout_ms": -500}}))
    assert get_compose_timeout_ms(cfg_file) == 1500

    cfg_file.write_text(json.dumps({"preferences": {"compose_timeout_ms": "fast"}}))
    assert get_compose_timeout_ms(cfg_file) == 1500

    cfg_file.write_text(json.dumps({"preferences": {"compose_timeout_ms": None}}))
    assert get_compose_timeout_ms(cfg_file) == 1500

    cfg_file.write_text(json.dumps({"preferences": {"compose_timeout_ms": True}}))
    assert get_compose_timeout_ms(cfg_file) == 1500

    cfg_file.write_text(json.dumps({"preferences": {"compose_timeout_ms": False}}))
    assert get_compose_timeout_ms(cfg_file) == 1500


def test_compose_timeout_reload_on_focus_in(tmp_path):
    import json
    import time
    from geezkey.ibus.engine import GeezKeyEngine

    cfg_file = tmp_path / "config.json"
    layouts_dir = tmp_path / "layouts"
    layouts_dir.mkdir(parents=True, exist_ok=True)
    cfg_file.write_text(json.dumps({"current_layout": "default", "preferences": {"compose_timeout_ms": 1000}}))

    engine = GeezKeyEngine(config_dir=tmp_path)
    assert engine._compose_timeout_ms == 1000

    # Update timeout in config.json
    time.sleep(0.01)
    cfg_file.write_text(json.dumps({"current_layout": "default", "preferences": {"compose_timeout_ms": 3500}}))

    # Focus in triggers reload
    engine.do_focus_in()
    assert engine._compose_timeout_ms == 3500


def test_ibus_engine_preedit_and_timeout_commit_flow(tmp_path):
    from geezkey.ibus.engine import GeezKeyEngine

    engine = GeezKeyEngine(config_dir=tmp_path)

    committed = []
    preedits = []
    hides = []

    engine.commit_text = lambda txt: committed.append(txt.get_text())
    engine.update_preedit_text = lambda txt, pos, vis: preedits.append(txt.get_text())
    engine.hide_preedit_text = lambda: hides.append(True)

    # Keycode 35 is KEY_H -> preedit should show 6th form 'ህ'
    res = engine.do_process_key_event(0, 35, 0)
    assert res is True
    assert preedits[-1] == "ህ"
    assert len(committed) == 0

    # Keycode 30 is KEY_A -> preedit should update to 4th form 'ሃ'
    res = engine.do_process_key_event(0, 30, 0)
    assert res is True
    assert preedits[-1] == "ሃ"
    assert len(committed) == 0

    # Simulate timeout callback firing
    engine._on_timeout_cb()
    assert len(committed) == 1
    assert committed[0] == "ሃ"
    assert len(hides) > 0


def test_ibus_engine_backspace_cancels_preedit(tmp_path):
    from geezkey.ibus.engine import GeezKeyEngine

    engine = GeezKeyEngine(config_dir=tmp_path)

    committed = []
    hides = []

    engine.commit_text = lambda txt: committed.append(txt.get_text())
    engine.update_preedit_text = lambda txt, pos, vis: None
    engine.hide_preedit_text = lambda: hides.append(True)

    # Keycode 35 is KEY_H -> enters pending
    engine.do_process_key_event(0, 35, 0)
    assert engine.compose_engine.has_pending is True

    # Keycode 14 is Backspace while pending -> consumed, preedit hidden, not committed
    res = engine.do_process_key_event(0, 14, 0)
    assert res is True
    assert engine.compose_engine.has_pending is False
    assert len(hides) == 1
    assert len(committed) == 0

    # Keycode 14 while idle -> passthrough (consumed is False)
    res_idle = engine.do_process_key_event(0, 14, 0)
    assert res_idle is False


def test_ibus_engine_escape_commits_preedit_and_passes_through(tmp_path):
    from geezkey.ibus.engine import GeezKeyEngine

    engine = GeezKeyEngine(config_dir=tmp_path)

    committed = []
    hides = []

    engine.commit_text = lambda txt: committed.append(txt.get_text())
    engine.update_preedit_text = lambda txt, pos, vis: None
    engine.hide_preedit_text = lambda: hides.append(True)

    # Keycode 35 is KEY_H
    engine.do_process_key_event(0, 35, 0)

    # Keycode 1 is Escape -> commits pending text, passes Escape through
    res = engine.do_process_key_event(0, 1, 0)
    assert res is False
    assert committed == ["ህ"]
    assert len(hides) == 1
    assert engine.compose_engine.has_pending is False


def test_ibus_engine_focus_out_commits_preedit(tmp_path):
    from geezkey.ibus.engine import GeezKeyEngine

    engine = GeezKeyEngine(config_dir=tmp_path)

    committed = []
    engine.commit_text = lambda txt: committed.append(txt.get_text())
    engine.update_preedit_text = lambda txt, pos, vis: None
    engine.hide_preedit_text = lambda: None

    engine.do_process_key_event(0, 35, 0)
    assert engine.compose_engine.has_pending is True

    engine.do_focus_out()
    assert committed == ["ህ"]
    assert engine.compose_engine.has_pending is False


def test_ibus_engine_disable_and_reset_commit_preedit(tmp_path):
    from geezkey.ibus.engine import GeezKeyEngine

    engine = GeezKeyEngine(config_dir=tmp_path)

    committed = []
    engine.commit_text = lambda txt: committed.append(txt.get_text())
    engine.update_preedit_text = lambda txt, pos, vis: None
    engine.hide_preedit_text = lambda: None

    # Test disable
    engine.do_process_key_event(0, 35, 0)
    engine.do_disable()
    assert committed == ["ህ"]

    # Test reset
    committed.clear()
    engine.do_process_key_event(0, 35, 0)
    engine.do_reset()
    assert committed == ["ህ"]


def test_ibus_engine_unmapped_key_commits_pending(tmp_path):
    from geezkey.ibus.engine import GeezKeyEngine

    engine = GeezKeyEngine(config_dir=tmp_path)

    committed = []
    engine.commit_text = lambda txt: committed.append(txt.get_text())
    engine.update_preedit_text = lambda txt, pos, vis: None
    engine.hide_preedit_text = lambda: None

    engine.do_process_key_event(0, 35, 0)  # KEY_H
    # Keycode 28 is Enter (not in KEYCODE_TO_KEY)
    res = engine.do_process_key_event(0, 28, 0)
    assert res is False  # Passed through to application
    assert committed == ["ህ"]







def test_engine_loads_the_desktop_apps_xdg_layout(tmp_path, monkeypatch):
    from geezkey.core.config_manager import ConfigManager
    from geezkey.core.layout_manager import create_layout, set_active_layout
    from geezkey.ibus.engine import init_mapping_engine

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "preferences"))
    cm = ConfigManager()
    cm.ensure_initialized()
    assert create_layout(cm, "custom").ok
    layout, _ = cm.load_layout("custom")
    layout["layers"]["base"]["KEY_H"] = layout["layers"]["base"]["KEY_L"]
    assert cm.save_layout("custom", layout).ok
    assert set_active_layout(cm, "custom").ok
    assert init_mapping_engine().layout["layers"]["base"]["KEY_H"][0] == "ለ"
    assert not (tmp_path / ".config/geezkey").exists()
