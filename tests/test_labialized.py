"""Natural typing, application shortcut passthrough and legacy layout compatibility."""

from __future__ import annotations

import copy
import json
import unicodedata

import gi

gi.require_version("IBus", "1.0")
from gi.repository import IBus
import pytest

from geezkey.core.config_manager import ConfigManager
from geezkey.core.labialized import (
    BASE_TO_LABIALIZED,
    validate_chord_key,
    validate_chord_value,
)
from geezkey.core.layout_manager import export_layout, import_layout, install_bundled_v2_layout, restore_default_layout
from geezkey.core.layout_v2 import BUNDLED_V2_PATH, validate_layout_v2
from geezkey.core.v2_editor import V2LayoutEditSession
from geezkey.ibus.engine import GeezKeyEngine


def test_base_to_labialized_table():
    """Verify table has 26 pairs, 25 unique labialized characters, all ending in WA/WAA."""
    assert len(BASE_TO_LABIALIZED) == 26
    unique_labialized = set(BASE_TO_LABIALIZED.values())
    assert len(unique_labialized) == 25

    expected_25 = {
        "ኋ", "ሏ", "ሟ", "ሯ", "ሷ", "ሿ", "ቋ", "ቧ", "ቯ", "ቷ",
        "ቿ", "ኗ", "ኟ", "ኳ", "ዃ", "ዟ", "ዧ", "ዷ", "ጇ", "ጓ",
        "ጧ", "ጯ", "ጷ", "ፏ", "ፗ",
    }
    assert unique_labialized == expected_25

    # Check that ሀ is phonetic alias for ኋ
    assert BASE_TO_LABIALIZED["ሀ"] == "ኋ"
    assert BASE_TO_LABIALIZED["ኀ"] == "ኋ"

    # Verify unicode names
    for base, lab in BASE_TO_LABIALIZED.items():
        base_name = unicodedata.name(base)
        lab_name = unicodedata.name(lab)
        assert lab_name.endswith("WA") or lab_name.endswith("WAA")
        if base != "ሀ":
            # Consonant root matches
            consonant_root = base_name.replace("ETHIOPIC SYLLABLE ", "")[:-1]
            assert consonant_root in lab_name


def test_chord_validation():
    """Verify validation rules: bad modifiers, unknown key, empty value, value > 4, control characters."""
    # Key validation
    ok, _ = validate_chord_key("ctrl+shift+KEY_A")
    assert ok
    ok, _ = validate_chord_key("ctrl+shift+alt+KEY_Z")
    assert ok

    # Bad modifiers
    ok, err = validate_chord_key("shift+ctrl+KEY_A")
    assert not ok and "invalid chord modifier prefix" in err
    ok, err = validate_chord_key("alt+KEY_A")
    assert not ok and "invalid chord modifier prefix" in err

    # Unknown key
    ok, err = validate_chord_key("ctrl+shift+KEY_UNKNOWN")
    assert not ok and "invalid key name" in err

    # Value validation
    ok, _ = validate_chord_value("ሏ")
    assert ok
    ok, _ = validate_chord_value("1234")
    assert ok

    # Empty value
    ok, err = validate_chord_value("")
    assert not ok and "length must be 1 to 4" in err

    # Longer than 4
    ok, err = validate_chord_value("12345")
    assert not ok and "length must be 1 to 4" in err

    # Control character
    ok, err = validate_chord_value("\x00")
    assert not ok and "control characters" in err
    ok, err = validate_chord_value("A\nB")
    assert not ok and "control characters" in err

    # Schema validation through validate_layout_v2
    with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
        layout = json.load(f)

    valid_layout = copy.deepcopy(layout)
    valid_layout["chords"] = {"ctrl+shift+KEY_L": "ሏ", "ctrl+shift+alt+KEY_T": "ጧ"}
    res = validate_layout_v2(valid_layout)
    assert res.ok

    bad_layout = copy.deepcopy(layout)
    bad_layout["chords"] = {"invalid_chord": "ሏ"}
    res = validate_layout_v2(bad_layout)
    assert not res.ok
    assert any("chords:" in e for e in res.errors)


def test_import_export_round_trip_keeps_chords(tmp_path):
    """Verify import and export retain the chords field."""
    cm = ConfigManager(tmp_path / "config")
    cm.ensure_initialized()

    with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
        layout_data = json.load(f)

    layout_data["name"] = "Chord Test Layout"
    layout_data["chords"] = {
        "ctrl+shift+KEY_L": "ል",
        "ctrl+shift+alt+KEY_T": "ጥ",
    }

    # Save layout
    save_res = cm.save_layout("chord_test", layout_data)
    assert save_res.ok

    # Export layout
    export_file = tmp_path / "exported.json"
    exp_res = export_layout(cm, "chord_test", export_file)
    assert exp_res.ok
    assert export_file.is_file()

    with open(export_file, "r", encoding="utf-8") as f:
        exported_data = json.load(f)
    assert "chords" in exported_data
    assert exported_data["chords"] == layout_data["chords"]

    # Import layout under new name
    imp_res = import_layout(cm, export_file, new_name="imported_chord_test")
    assert imp_res.ok

    loaded_data, val_res = cm.load_layout("imported_chord_test")
    assert val_res.ok
    assert "chords" in loaded_data
    assert loaded_data["chords"] == layout_data["chords"]


def _simulate_key_event(engine: GeezKeyEngine, keycode: int, state: int) -> tuple[bool, list[str]]:
    committed: list[str] = []

    def mock_commit(text):
        if hasattr(text, "get_text"):
            committed.append(text.get_text())
        else:
            committed.append(str(text))

    engine.commit_text = mock_commit
    consumed = engine.do_process_key_event(0, keycode, state)
    return consumed, committed


def test_engine_passthrough_cases(tmp_path):
    """Verify Ctrl+Shift+A passes through; Ctrl+L passes through; Super+Ctrl+Shift+L passes through."""
    engine = GeezKeyEngine(config_dir=tmp_path)

    # Ctrl+Shift+A (KEY_A is a vowel key, not in chords table): evdev keycode 30
    consumed, committed = _simulate_key_event(engine, 30, 0x5)
    assert consumed is False
    assert committed == []

    # Ctrl+L (no Shift): Ctrl = 0x4
    consumed, committed = _simulate_key_event(engine, 38, 0x4)
    assert consumed is False
    assert committed == []

    # Super+Ctrl+Shift+L: Super (0x40 / MOD4_MASK) + Ctrl (0x4) + Shift (0x1)
    super_state = 0x40 | 0x4 | 0x1
    consumed, committed = _simulate_key_event(engine, 38, super_state)
    assert consumed is False
    assert committed == []

    # Key release is ignored
    release_state = 0x5 | IBus.ModifierType.RELEASE_MASK
    consumed, committed = _simulate_key_event(engine, 38, release_state)
    assert consumed is False
    assert committed == []



@pytest.mark.parametrize("enabled", [True, False])
def test_legacy_shortcuts_are_inert(tmp_path, enabled):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    layout, result = cm.load_layout("default")
    assert result.ok
    layout["chords"] = {"ctrl+shift+KEY_C": "ቿ", "ctrl+shift+alt+KEY_T": "ጧ"}
    assert cm.save_layout("custom", layout).ok
    cm.config_file.write_text(json.dumps({
        "current_layout": "custom", "preferences": {"labialized_shortcuts": enabled}
    }))
    engine = GeezKeyEngine(config_dir=tmp_path)
    for key, modifiers in ((46, 5), (20, 13), (46, 5 | 2 | 16)):
        assert _simulate_key_event(engine, key, modifiers) == (False, [])
    assert _simulate_key_event(engine, 35, 0) == (True, [])
    assert _simulate_key_event(engine, 46, 5) == (False, ["ህ"])
    assert not engine.compose_engine.has_pending


@pytest.mark.parametrize("keys,expected", [
    ([48, 22, 30], "ቧ"), ([38, 22, 30], "ሏ"), ([48, 22, 40, 30], "ቡኣ"),
])
def test_ibus_ua_typing(tmp_path, keys, expected):
    engine = GeezKeyEngine(config_dir=tmp_path)
    results = []
    for code in [*keys, 57]:
        consumed, committed = _simulate_key_event(engine, code, 0)
        assert consumed or code == 57
        results.extend(committed)
    assert "".join(results).rstrip(" ") == expected


@pytest.mark.parametrize("offset", [0, 8])
def test_custom_rule_shift_and_passthrough(tmp_path, offset):
    cm = ConfigManager(tmp_path / "config")
    cm.ensure_initialized()
    layout, result = cm.load_layout("default")
    assert result.ok
    layout["typing_rules"] = {"sZ": "ሠ", "bwa": "ቧ"}
    assert cm.save_layout("custom", layout).ok
    cm.config_file.write_text(json.dumps({"current_layout": "custom"}))
    engine = GeezKeyEngine(config_dir=cm.config_dir)
    commits = []
    engine.commit_text = lambda text: commits.append(text.get_text())
    assert engine.do_process_key_event(ord("s"), 31 + offset, 0)
    assert not engine.do_process_key_event(IBus.KEY_Shift_L, 42 + offset, 0)
    assert not commits
    assert engine.do_process_key_event(ord("Z"), 44 + offset, 1)
    assert not engine.do_process_key_event(ord("L"), 38 + offset, 5)
    assert commits == ["ሠ"]


def test_home_restore_default_removes_custom_chords(tmp_path):
    """Restore Default layout on Home page removes custom chords."""
    cm = ConfigManager(tmp_path / "geezkey")
    cm.ensure_initialized()
    install_bundled_v2_layout(cm, "default")

    layout, _ = cm.load_layout("default")
    layout["chords"] = {"ctrl+shift+KEY_H": "XYZ"}
    save_res = cm.save_layout("default", layout)
    assert save_res.ok is True

    loaded, _ = cm.load_layout("default")
    assert loaded["chords"]["ctrl+shift+KEY_H"] == "XYZ"

    res = restore_default_layout(cm)
    assert res.ok is True

    restored, _ = cm.load_layout("default")
    assert "chords" not in restored


def test_assignments_reset_all_removes_custom_chords():
    """Key assignments session reset_all() pops 'chords' field."""
    with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
        layout_data = json.load(f)
    layout_data["chords"] = {"ctrl+shift+KEY_H": "XYZ"}
    session = V2LayoutEditSession(
        layout_dict=layout_data,
        default_layout_dict=copy.deepcopy(layout_data),
    )
    assert "chords" in session.to_layout_dict()
    ok, msg = session.reset_all()
    assert ok is True
    assert "chords" not in session.to_layout_dict()


def test_desktop_switching_shortcuts_pass_through(tmp_path):
    engine = GeezKeyEngine(config_dir=tmp_path)
    for state in (IBus.ModifierType.SUPER_MASK, IBus.ModifierType.MOD4_MASK):
        assert _simulate_key_event(engine, 57, state) == (False, [])
        assert _simulate_key_event(engine, 57, state | IBus.ModifierType.SHIFT_MASK) == (False, [])
