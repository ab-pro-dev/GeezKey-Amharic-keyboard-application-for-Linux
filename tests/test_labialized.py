"""Tests for labialized shortcut chords (step L2b).

Covers:
- Table pairs and 25 unique labialized characters verified with unicodedata.name
- default_chords() matching expected default layout mappings
- effective_chords() behavior (absent, present, empty dict)
- Chord validation (bad modifiers, unknown key, empty value, value > 4, control characters)
- Import / export round trip preserving chords field
- Engine chord execution:
  - Ctrl+Shift+L -> ሏ, Ctrl+Shift+T -> ቷ, Ctrl+Shift+Alt+T -> ጧ, Ctrl+Shift+H -> ኋ
  - Caps Lock and Num Lock set
  - Ctrl+Shift+A passes through, Ctrl+L passes through, Super+Ctrl+Shift+L passes through
  - Key release ignored
  - Preference switch off passes through
  - Pending consonant finished first
  - Custom chord layout {"ctrl+shift+KEY_L": "ል"} -> Ctrl+Shift+L gives ል, Ctrl+Shift+T passes through
  - Custom layout with another family on L changes default result
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
import tempfile
from typing import Any
import unicodedata

import gi

gi.require_version("IBus", "1.0")
from gi.repository import IBus
import pytest

from geezkey.core.config_manager import ConfigManager
from geezkey.core.labialized import (
    BASE_TO_LABIALIZED,
    default_chords,
    effective_chords,
    format_chord_display,
    validate_chord_key,
    validate_chord_value,
)
from geezkey.core.layout_manager import export_layout, import_layout
from geezkey.core.layout_v2 import BUNDLED_V2_PATH, validate_layout_v2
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


def test_default_chords_default_layout():
    """Verify default_chords for default layout matches expected lists exactly."""
    with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
        layout = json.load(f)

    chords = default_chords(layout)

    expected_ctrl_shift = {
        "ctrl+shift+KEY_H": "ኋ",
        "ctrl+shift+KEY_L": "ሏ",
        "ctrl+shift+KEY_M": "ሟ",
        "ctrl+shift+KEY_R": "ሯ",
        "ctrl+shift+KEY_S": "ሷ",
        "ctrl+shift+KEY_Q": "ቋ",
        "ctrl+shift+KEY_B": "ቧ",
        "ctrl+shift+KEY_V": "ቯ",
        "ctrl+shift+KEY_T": "ቷ",
        "ctrl+shift+KEY_C": "ቿ",
        "ctrl+shift+KEY_N": "ኗ",
        "ctrl+shift+KEY_K": "ኳ",
        "ctrl+shift+KEY_Z": "ዟ",
        "ctrl+shift+KEY_D": "ዷ",
        "ctrl+shift+KEY_J": "ጇ",
        "ctrl+shift+KEY_G": "ጓ",
        "ctrl+shift+KEY_F": "ፏ",
        "ctrl+shift+KEY_P": "ፗ",
    }

    expected_ctrl_shift_alt = {
        "ctrl+shift+alt+KEY_S": "ሿ",
        "ctrl+shift+alt+KEY_T": "ጧ",
        "ctrl+shift+alt+KEY_C": "ጯ",
        "ctrl+shift+alt+KEY_N": "ኟ",
        "ctrl+shift+alt+KEY_K": "ዃ",
        "ctrl+shift+alt+KEY_Z": "ዧ",
        "ctrl+shift+alt+KEY_P": "ጷ",
        "ctrl+shift+alt+KEY_X": "ኋ",
    }

    actual_ctrl_shift = {k: v for k, v in chords.items() if not k.startswith("ctrl+shift+alt+")}
    actual_ctrl_shift_alt = {k: v for k, v in chords.items() if k.startswith("ctrl+shift+alt+")}

    assert actual_ctrl_shift == expected_ctrl_shift
    assert actual_ctrl_shift_alt == expected_ctrl_shift_alt
    assert len(chords) == 26


def test_effective_chords_absent_present_empty():
    """Verify effective_chords behavior: absent -> defaults, present -> exact, empty -> empty."""
    with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
        layout = json.load(f)

    # 1. Field absent -> defaults
    assert "chords" not in layout
    assert effective_chords(layout) == default_chords(layout)

    # 2. Field present -> exact field
    custom_layout = copy.deepcopy(layout)
    custom_layout["chords"] = {"ctrl+shift+KEY_L": "ሏ"}
    eff = effective_chords(custom_layout)
    assert eff == {"ctrl+shift+KEY_L": "ሏ"}

    # 3. Empty object -> all unassigned
    empty_layout = copy.deepcopy(layout)
    empty_layout["chords"] = {}
    assert effective_chords(empty_layout) == {}

    # 4. None layout -> empty dict
    assert effective_chords(None) == {}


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


def test_engine_chord_mappings(tmp_path):
    """Verify Ctrl+Shift+L gives ሏ, Ctrl+Shift+T gives ቷ, Ctrl+Shift+Alt+T gives ጧ, Ctrl+Shift+H gives ኋ."""
    engine = GeezKeyEngine(config_dir=tmp_path)

    # KEY_L = keycode 38
    # Ctrl = 0x4, Shift = 0x1 -> 0x5
    consumed, committed = _simulate_key_event(engine, 38, 0x5)
    assert consumed is True
    assert committed == ["ሏ"]

    # KEY_T = keycode 20
    consumed, committed = _simulate_key_event(engine, 20, 0x5)
    assert consumed is True
    assert committed == ["ቷ"]

    # KEY_T = keycode 20 with Ctrl+Shift+Alt (0x4 | 0x1 | 0x8 = 0xD)
    consumed, committed = _simulate_key_event(engine, 20, 0xD)
    assert consumed is True
    assert committed == ["ጧ"]

    # KEY_H = keycode 35
    consumed, committed = _simulate_key_event(engine, 35, 0x5)
    assert consumed is True
    assert committed == ["ኋ"]


def test_engine_chords_with_caps_and_num_lock(tmp_path):
    """Verify chords still work when Caps Lock (0x2) and Num Lock (0x10) are set."""
    engine = GeezKeyEngine(config_dir=tmp_path)

    # State: Ctrl (0x4) + Shift (0x1) + Caps Lock (0x2) + Num Lock (0x10) = 0x17
    lock_state = 0x4 | 0x1 | 0x2 | 0x10
    consumed, committed = _simulate_key_event(engine, 38, lock_state)  # KEY_L
    assert consumed is True
    assert committed == ["ሏ"]

    consumed, committed = _simulate_key_event(engine, 35, lock_state)  # KEY_H
    assert consumed is True
    assert committed == ["ኋ"]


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

    # Switch off preference passes through
    engine._labialized_shortcuts = False
    consumed, committed = _simulate_key_event(engine, 38, 0x5)
    assert consumed is False
    assert committed == []


def test_engine_pending_consonant_finished_first(tmp_path):
    """Verify that a pending consonant is finished (committed) before the chord character."""
    engine = GeezKeyEngine(config_dir=tmp_path)
    committed: list[str] = []

    def mock_commit(text):
        if hasattr(text, "get_text"):
            committed.append(text.get_text())
        else:
            committed.append(str(text))

    engine.commit_text = mock_commit

    # 1. Type base consonant H (keycode 35, state 0) -> puts 'ሀ' in preedit/pending
    c1 = engine.do_process_key_event(0, 35, 0)
    assert c1 is True
    assert engine.compose_engine.has_pending is True

    # 2. Press Ctrl+Shift+L (keycode 38, state 0x5)
    c2 = engine.do_process_key_event(0, 38, 0x5)
    assert c2 is True
    assert engine.compose_engine.has_pending is False

    # Pending 'ህ' must be committed first, followed by 'ሏ'
    assert committed == ["ህ", "ሏ"]


def test_engine_custom_layout_chords(tmp_path):
    """Verify layout with custom chords {"ctrl+shift+KEY_L": "ል"}."""
    cm = ConfigManager(tmp_path / "config")
    cm.ensure_initialized()

    with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
        layout_data = json.load(f)

    layout_data["name"] = "Custom Chord Layout"
    layout_data["chords"] = {"ctrl+shift+KEY_L": "ል"}

    cm.save_layout("custom_chord", layout_data)
    with open(cm.config_file, "w", encoding="utf-8") as f:
        json.dump({"current_layout": "custom_chord"}, f)

    engine = GeezKeyEngine(config_dir=cm.config_dir)

    # Ctrl+Shift+L should produce custom value "ል"
    consumed, committed = _simulate_key_event(engine, 38, 0x5)
    assert consumed is True
    assert committed == ["ል"]

    # Ctrl+Shift+T is unassigned in this custom layout -> should pass through
    consumed, committed = _simulate_key_event(engine, 20, 0x5)
    assert consumed is False
    assert committed == []


def test_engine_custom_layout_family_change_changes_default(tmp_path):
    """Verify that a custom layout with another family on L changes default chord result."""
    cm = ConfigManager(tmp_path / "config")
    cm.ensure_initialized()

    with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
        layout_data = json.load(f)

    # Replace KEY_L family with 'መ' family (መ ሙ ሚ ማ ሜ ም ሞ)
    m_family = ["መ", "ሙ", "ሚ", "ማ", "ሜ", "ም", "ሞ"]
    layout_data["layers"]["base"]["KEY_L"] = m_family

    cm.save_layout("m_on_l", layout_data)
    with open(cm.config_file, "w", encoding="utf-8") as f:
        json.dump({"current_layout": "m_on_l"}, f)

    engine = GeezKeyEngine(config_dir=cm.config_dir)

    # In this layout, KEY_L's base consonant is 'መ', so default chord should produce 'ሟ'
    consumed, committed = _simulate_key_event(engine, 38, 0x5)
    assert consumed is True
    assert committed == ["ሟ"]
