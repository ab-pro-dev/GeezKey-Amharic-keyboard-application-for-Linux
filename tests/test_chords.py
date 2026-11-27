"""Unit tests for customizable letter shortcut chords (step L2c)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from unittest.mock import patch

import pytest

from geezkey.core.chords import (
    check_language_switch_conflict,
    find_conflict,
    get_known_keys,
    remove_chord,
    reset_chords,
    set_chord,
    validate_chord,
    validate_value,
)
from geezkey.core.config_manager import ConfigManager
from geezkey.core.labialized import (
    BASE_TO_LABIALIZED,
    default_chords,
    effective_chords,
    format_chord_display,
)
from geezkey.core.layout_manager import (
    export_layout,
    import_layout,
    install_bundled_v2_layout,
    restore_default_layout,
)
from geezkey.core.v2_editor import V2LayoutEditSession
from geezkey.core.layout_v2 import BUNDLED_V2_PATH, validate_layout_v2
from geezkey.ibus.engine import GeezKeyEngine


@pytest.fixture
def sample_layout() -> dict:
    return {
        "schema_version": 2,
        "name": "Test Layout",
        "layers": {
            "base": {
                "KEY_H": ["ሀ", "ሁ", "ሂ", "ሃ", "ሄ", "ህ", "ሆ"],
                "KEY_L": ["ለ", "ሉ", "ሊ", "ላ", "ሌ", "ል", "ሎ"],
                "KEY_M": ["መ", "ሙ", "ሚ", "ማ", "ሜ", "ም", "ሞ"],
            },
            "shift": {
                "KEY_T": ["ጠ", "ጡ", "ጢ", "ጣ", "ጤ", "ጥ", "ጦ"],
            },
        },
    }


def test_default_chords_effective_table_when_no_chords_field(sample_layout):
    """Layout with no chords field returns all defaults in effective table."""
    assert "chords" not in sample_layout
    eff = effective_chords(sample_layout)
    assert len(eff) == 4
    assert eff["ctrl+shift+KEY_H"] == "ኋ"
    assert eff["ctrl+shift+KEY_L"] == "ሏ"
    assert eff["ctrl+shift+KEY_M"] == "ሟ"
    assert eff["ctrl+shift+alt+KEY_T"] == "ጧ"


def test_set_chord_first_edit_copies_full_table_plus_change(sample_layout):
    """First edit on layout without chords writes the full table plus the change."""
    assert "chords" not in sample_layout
    ok, msg = set_chord(sample_layout, "ctrl+shift+KEY_Z", "ዟ")
    assert ok is True
    assert "chords" in sample_layout
    # All 4 original defaults plus the new override must exist
    assert sample_layout["chords"]["ctrl+shift+KEY_H"] == "ኋ"
    assert sample_layout["chords"]["ctrl+shift+KEY_L"] == "ሏ"
    assert sample_layout["chords"]["ctrl+shift+KEY_M"] == "ሟ"
    assert sample_layout["chords"]["ctrl+shift+alt+KEY_T"] == "ጧ"
    assert sample_layout["chords"]["ctrl+shift+KEY_Z"] == "ዟ"

    eff = effective_chords(sample_layout)
    assert eff["ctrl+shift+KEY_Z"] == "ዟ"
    assert eff["ctrl+shift+KEY_H"] == "ኋ"


def test_set_chord_refuses_existing_chord_without_replace(sample_layout):
    """Setting an existing chord without replace=True is refused."""
    ok, _ = set_chord(sample_layout, "ctrl+shift+KEY_H", "XYZ", replace=False)
    assert ok is False
    # Value must remain untouched
    assert effective_chords(sample_layout)["ctrl+shift+KEY_H"] == "ኋ"


def test_set_chord_with_replace_overwrites(sample_layout):
    """Setting an existing chord with replace=True overwrites it."""
    ok, msg = set_chord(sample_layout, "ctrl+shift+KEY_H", "XYZ", replace=True)
    assert ok is True
    assert sample_layout["chords"]["ctrl+shift+KEY_H"] == "XYZ"
    assert effective_chords(sample_layout)["ctrl+shift+KEY_H"] == "XYZ"
    # Other defaults must still remain in effective table
    assert effective_chords(sample_layout)["ctrl+shift+KEY_L"] == "ሏ"


def test_set_chord_refuses_language_switch_conflict(sample_layout):
    """Chord matching the desktop language-switch shortcut is refused with explanation."""
    with patch("geezkey.services.shortcut_service.get_current_bindings") as mock_bindings:
        mock_bindings.return_value = {
            ("org.gnome.desktop.wm.keybindings", "switch-input-source"): ["<Control><Shift>k"]
        }
        ok, err = set_chord(sample_layout, "ctrl+shift+KEY_K", "ኳ")
        assert ok is False
        assert "conflicts with the desktop language-switch shortcut" in err


def test_set_chord_refuses_modifier_keys(sample_layout):
    """Chord on modifier keys is rejected."""
    for mod_key in ("KEY_LEFTSHIFT", "KEY_LEFTCTRL", "KEY_LEFTALT", "KEY_CAPSLOCK"):
        ok, err = set_chord(sample_layout, f"ctrl+shift+{mod_key}", "ሀ")
        assert ok is False
        assert "Modifier keys cannot be used" in err


def test_remove_chord_removes_one_others_remain(sample_layout):
    """Removing one chord leaves others in the chords table."""
    ok, _ = set_chord(sample_layout, "ctrl+shift+KEY_Z", "ዟ")
    assert ok is True
    ok, msg = remove_chord(sample_layout, "ctrl+shift+KEY_H")
    assert ok is True
    assert "ctrl+shift+KEY_H" not in sample_layout["chords"]
    assert sample_layout["chords"]["ctrl+shift+KEY_L"] == "ሏ"
    assert sample_layout["chords"]["ctrl+shift+KEY_Z"] == "ዟ"


def test_remove_chord_last_entry_leaves_empty_dict():
    """Removing the last chord leaves 'chords': {} rather than removing the field."""
    layout = {
        "schema_version": 2,
        "name": "Single Chord",
        "layers": {"base": {"KEY_A": ["አ"]}},
        "chords": {"ctrl+shift+KEY_A": "አ"},
    }
    ok, msg = remove_chord(layout, "ctrl+shift+KEY_A")
    assert ok is True
    assert "chords" in layout
    assert layout["chords"] == {}
    assert effective_chords(layout) == {}


def test_reset_chords_removes_chords_field_completely(sample_layout):
    """reset_chords completely removes the chords field and defaults return."""
    set_chord(sample_layout, "ctrl+shift+KEY_H", "XYZ", replace=True)
    assert "chords" in sample_layout
    assert sample_layout["chords"]["ctrl+shift+KEY_H"] == "XYZ"

    ok, msg = reset_chords(sample_layout)
    assert ok is True
    assert "chords" not in sample_layout
    assert effective_chords(sample_layout)["ctrl+shift+KEY_H"] == "ኋ"


def test_find_conflict(sample_layout):
    """find_conflict identifies existing mapped characters."""
    assert find_conflict(sample_layout, "ctrl+shift+KEY_H") == "ኋ"
    assert find_conflict(sample_layout, "ctrl+shift+KEY_Z") is None


def test_validate_chord_and_value():
    """validate_chord and validate_value verify syntax and content."""
    assert validate_chord("ctrl+shift+KEY_A")[0] is True
    assert validate_chord("ctrl+shift+alt+KEY_B")[0] is True
    assert validate_chord("invalid+KEY_A")[0] is False
    assert validate_chord("ctrl+shift+KEY_UNKNOWN")[0] is False

    assert validate_value("ሀ")[0] is True
    assert validate_value("1234")[0] is True
    assert validate_value("")[0] is False
    assert validate_value("12345")[0] is False
    assert validate_value("\x00")[0] is False


def test_home_restore_default_removes_custom_chords(tmp_path):
    """Restore Default layout on Home page removes custom chords."""
    cm = ConfigManager(tmp_path / "geezkey")
    cm.ensure_initialized()
    install_bundled_v2_layout(cm, "default")

    layout, _ = cm.load_layout("default")
    ok, _ = set_chord(layout, "ctrl+shift+KEY_H", "XYZ", replace=True)
    assert ok is True
    save_res = cm.save_layout("default", layout)
    assert save_res.ok is True

    loaded, _ = cm.load_layout("default")
    assert loaded["chords"]["ctrl+shift+KEY_H"] == "XYZ"

    res = restore_default_layout(cm)
    assert res.ok is True

    restored, _ = cm.load_layout("default")
    assert "chords" not in restored
    assert effective_chords(restored)["ctrl+shift+KEY_H"] == "ኋ"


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


def test_import_export_preserves_chords_field(tmp_path):
    """Exporting and importing a layout preserves the chords field unchanged."""
    cm = ConfigManager(tmp_path / "geezkey")
    cm.ensure_initialized()
    install_bundled_v2_layout(cm, "test_exp")

    layout, _ = cm.load_layout("test_exp")
    ok, _ = set_chord(layout, "ctrl+shift+KEY_H", "XYZ", replace=True)
    assert ok is True
    save_res = cm.save_layout("test_exp", layout)
    assert save_res.ok is True

    export_path = tmp_path / "exported.json"
    exp_res = export_layout(cm, "test_exp", export_path)
    assert exp_res.ok is True

    with open(export_path, "r", encoding="utf-8") as f:
        exported_data = json.load(f)
    assert exported_data.get("chords", {}).get("ctrl+shift+KEY_H") == "XYZ"

    imp_res = import_layout(cm, export_path, "test_imp")
    assert imp_res.ok is True

    imported, _ = cm.load_layout("test_imp")
    assert imported.get("chords", {}).get("ctrl+shift+KEY_H") == "XYZ"


def test_engine_executes_custom_chord_changes(tmp_path):
    """GeezKeyEngine uses effective_chords and commits custom chord character."""
    cm = ConfigManager(tmp_path / "geezkey")
    cm.ensure_initialized()
    install_bundled_v2_layout(cm, "default")

    layout, _ = cm.load_layout("default")
    # Remap Ctrl+Shift+H to custom character "XYZ"
    ok, _ = set_chord(layout, "ctrl+shift+KEY_H", "XYZ", replace=True)
    assert ok is True
    cm.save_layout("default", layout)

    with open(cm.config_file, "w", encoding="utf-8") as f:
        json.dump({"current_layout": "default"}, f)

    engine = GeezKeyEngine(config_dir=cm.config_dir)

    committed = []
    def mock_commit(text):
        if hasattr(text, "get_text"):
            committed.append(text.get_text())
        else:
            committed.append(str(text))
    engine.commit_text = mock_commit

    # Simulate Ctrl+Shift+H press (evdev keycode 35, Ctrl 0x4 | Shift 0x1 = 0x5)
    consumed = engine.do_process_key_event(0, 35, 0x5)
    assert consumed is True
    assert committed == ["XYZ"]
