"""Unit tests for Layout v2 editor session and pure logic."""

import copy
import json
from pathlib import Path
import pytest

from geezkey.core.layout_v2 import BUNDLED_V2_PATH, validate_layout_v2
from geezkey.core.v2_editor import (
    KEY_LABEL_MAP,
    V2LayoutEditSession,
    V2PanelState,
    decide_panel_state,
    decide_reset_status_message,
    load_bundled_v2_default,
)


@pytest.fixture
def default_v2():
    with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def session(default_v2):
    return V2LayoutEditSession(default_v2)


def test_load_initial_layout(session):
    assert session.is_dirty is False
    entry_b = session.get_entry("base", "KEY_B")
    assert isinstance(entry_b, list)
    assert len(entry_b) == 7
    assert entry_b[0] == "በ"


def test_get_entry_consonant_family(session):
    entry = session.get_entry("base", "KEY_B")
    assert entry == ["በ", "ቡ", "ቢ", "ባ", "ቤ", "ብ", "ቦ"]


def test_get_entry_direct_char(session):
    assert session.get_entry("base", "KEY_1") == "1"
    assert session.get_entry("base", "KEY_DOT") == "።"
    assert session.get_entry("shift", "KEY_SEMICOLON") == "፡"


def test_get_entry_unmapped(session):
    assert session.get_entry("shift", "KEY_1") is None
    assert session.get_entry("base", "KEY_SPACE") is None


def test_get_entry_invalid_key_or_layer(session):
    assert session.get_entry("invalid_layer", "KEY_B") is None
    assert session.get_entry("base", "KEY_INVALID_NAME") is None


def test_is_editable_key_allowed(session):
    assert session.is_editable_key("KEY_B") is True
    assert session.is_editable_key("KEY_S") is True
    assert session.is_editable_key("KEY_DOT") is True


def test_is_editable_key_vowels_rejected(session):
    # Standard vowels table contains A, U, I, E, O
    for vk in ("KEY_A", "KEY_U", "KEY_I", "KEY_E", "KEY_O"):
        assert session.is_editable_key(vk) is False


def test_is_editable_key_double_press_rejected(session):
    assert session.is_editable_key("KEY_A") is False


def test_is_editable_key_invalid_key(session):
    assert session.is_editable_key("NOT_A_KEY") is False
    assert session.is_editable_key("") is False


def test_set_family_success_base_layer(session):
    new_fam = ["ሸ", "ሹ", "ሺ", "ሻ", "ሼ", "ሽ", "ሾ"]
    ok, msg = session.set_family("base", "KEY_B", new_fam)
    assert ok is True
    assert "Assigned family" in msg
    assert session.get_entry("base", "KEY_B") == new_fam
    assert session.is_dirty is True


def test_set_family_success_shift_layer(session):
    new_fam = ["ጸ", "ጹ", "ጺ", "ጻ", "ጼ", "ጽ", "ጾ"]
    ok, msg = session.set_family("shift", "KEY_B", new_fam)
    assert ok is True
    assert session.get_entry("shift", "KEY_B") == new_fam
    assert session.is_dirty is True


def test_set_family_preserves_eighth_form(session):
    # 8-form input (with labialized form)
    eight_forms = ["ቀ", "ቁ", "ቂ", "ቃ", "ቄ", "ቅ", "ቆ", "ቈ"]
    ok, msg = session.set_family("base", "KEY_Q", eight_forms)
    assert ok is True
    entry = session.get_entry("base", "KEY_Q")
    assert entry == eight_forms
    assert session.to_layout_dict()["layers"]["base"]["KEY_Q"] == eight_forms


def test_set_family_rejects_too_few_forms(session):
    ok, msg = session.set_family("base", "KEY_B", ["በ", "ቡ", "ቢ"])
    assert ok is False
    assert "at least 7 forms" in msg


def test_set_family_rejects_empty_or_whitespace_form(session):
    bad_forms = ["በ", "ቡ", " ", "ባ", "ቤ", "ብ", "ቦ"]
    ok, msg = session.set_family("base", "KEY_B", bad_forms)
    assert ok is False
    assert "non-whitespace character" in msg


def test_set_family_rejects_multi_char_form(session):
    bad_forms = ["በ", "ቡ", "ቢቢ", "ባ", "ቤ", "ብ", "ቦ"]
    ok, msg = session.set_family("base", "KEY_B", bad_forms)
    assert ok is False
    assert "single" in msg


def test_set_family_rejects_vowel_key(session):
    ok, msg = session.set_family("base", "KEY_A", ["በ", "ቡ", "ቢ", "ባ", "ቤ", "ብ", "ቦ"])
    assert ok is False
    assert "vowel key" in msg


def test_set_family_rejects_invalid_layer(session):
    ok, msg = session.set_family("alt", "KEY_B", ["በ", "ቡ", "ቢ", "ባ", "ቤ", "ብ", "ቦ"])
    assert ok is False
    assert "Invalid layer" in msg


def test_set_form_1_based_index(session):
    ok, msg = session.set_form("base", "KEY_B", 3, "ጱ")
    assert ok is True
    entry = session.get_entry("base", "KEY_B")
    assert entry[2] == "ጱ"
    assert session.is_dirty is True


def test_set_form_0_based_index(session):
    ok, msg = session.set_form("base", "KEY_B", 0, "ፐ")
    assert ok is True
    entry = session.get_entry("base", "KEY_B")
    assert entry[0] == "ፐ"


def test_set_form_out_of_range_index(session):
    ok, msg = session.set_form("base", "KEY_B", 9, "ፐ")
    assert ok is False
    assert "out of range" in msg


def test_set_form_on_non_family_key(session):
    # KEY_1 is direct, not family
    ok, msg = session.set_form("base", "KEY_1", 1, "ፐ")
    assert ok is False
    assert "does not have a family assigned" in msg


def test_set_form_rejects_multi_char(session):
    ok, msg = session.set_form("base", "KEY_B", 1, "ፐፐ")
    assert ok is False
    assert "single non-whitespace" in msg


def test_set_direct_punctuation(session):
    ok, msg = session.set_direct("base", "KEY_SLASH", "፨")
    assert ok is True
    assert session.get_entry("base", "KEY_SLASH") == "፨"
    assert session.is_dirty is True


def test_set_direct_digit(session):
    ok, msg = session.set_direct("shift", "KEY_1", "፩")
    assert ok is True
    assert session.get_entry("shift", "KEY_1") == "፩"


def test_clear_key(session):
    assert session.get_entry("base", "KEY_B") is not None
    ok, msg = session.clear("base", "KEY_B")
    assert ok is True
    assert session.get_entry("base", "KEY_B") is None
    assert session.is_dirty is True


def test_reset_key_from_default(session):
    # Mutate KEY_B
    session.set_family("base", "KEY_B", ["ሸ", "ሹ", "ሺ", "ሻ", "ሼ", "ሽ", "ሾ"])
    assert session.get_entry("base", "KEY_B")[0] == "ሸ"

    ok, msg = session.reset_key("base", "KEY_B")
    assert ok is True
    assert session.get_entry("base", "KEY_B")[0] == "በ"


def test_reset_all_from_default(session):
    session.set_family("base", "KEY_B", ["ሸ", "ሹ", "ሺ", "ሻ", "ሼ", "ሽ", "ሾ"])
    session.clear("base", "KEY_DOT")
    assert session.is_dirty is True

    ok, msg = session.reset_all()
    assert ok is True
    assert session.get_entry("base", "KEY_B")[0] == "በ"
    assert session.get_entry("base", "KEY_DOT") == "።"


def test_is_dirty_tracking_and_discard(session):
    assert session.is_dirty is False
    session.set_direct("base", "KEY_DOT", ".")
    assert session.is_dirty is True

    session.discard_changes()
    assert session.is_dirty is False
    assert session.get_entry("base", "KEY_DOT") == "።"


def test_duplicate_report_no_duplicates(session):
    # Bundled default has each family on exactly one key
    dups = session.duplicate_report()
    assert dups == []


def test_duplicate_report_with_duplicates(session):
    # Assign 'በ' family to KEY_V as well
    fam_b = session.get_entry("base", "KEY_B")
    session.set_family("base", "KEY_V", fam_b)
    dups = session.duplicate_report()
    assert len(dups) == 1
    assert "Family 'በ' is assigned to multiple keys" in dups[0]
    assert "base.KEY_B" in dups[0] and "base.KEY_V" in dups[0]


def test_to_layout_dict_roundtrip_validates_v2(session):
    session.set_family("base", "KEY_B", ["ሸ", "ሹ", "ሺ", "ሻ", "ሼ", "ሽ", "ሾ"])
    session.set_direct("shift", "KEY_SLASH", "፧")

    result = session.to_layout_dict()
    assert result["schema_version"] == 2
    assert result["layers"]["base"]["KEY_B"] == ["ሸ", "ሹ", "ሺ", "ሻ", "ሼ", "ሽ", "ሾ"]
    assert result["layers"]["shift"]["KEY_SLASH"] == "፧"

    # Must pass validate_layout_v2
    val = validate_layout_v2(result)
    assert val.ok is True


def test_v2_editor_does_not_import_gtk():
    import ast
    # Verify module has no GTK/IBus attributes or imports
    import geezkey.core.v2_editor as mod
    for imp in ("gi", "Gtk", "Adw", "Gio", "GLib", "IBus"):
        assert imp not in dir(mod)
    source = mod.__loader__.get_source("geezkey.core.v2_editor")
    tree = ast.parse(source)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    for imp in ("gi", "Gtk", "Adw", "Gio", "GLib", "IBus"):
        assert imp not in imported


def test_decide_reset_status_message_already_at_default():
    # When is_dirty is False, always return "Already at default."
    assert decide_reset_status_message("reset_all", is_dirty=False) == "Already at default."
    assert decide_reset_status_message("reset_key", is_dirty=False, key_name="KEY_B") == "Already at default."
    assert decide_reset_status_message("unknown", is_dirty=False) == "Already at default."


def test_decide_reset_status_message_dirty_save_to_apply():
    # When is_dirty is True, must instruct to save to apply
    msg_all = decide_reset_status_message("reset_all", is_dirty=True)
    assert "Save to apply" in msg_all
    assert "All key assignments reset" in msg_all

    msg_key = decide_reset_status_message("reset_key", is_dirty=True, key_name="KEY_B")
    assert "Save to apply" in msg_key
    assert "KEY_B" in msg_key

    msg_key_noname = decide_reset_status_message("reset_key", is_dirty=True)
    assert "Save to apply" in msg_key_noname


def test_session_reset_already_at_default_dirty_status(session):
    # Fresh default layout has nothing dirty
    assert session.is_dirty is False
    session.reset_all()
    assert session.is_dirty is False
    msg = decide_reset_status_message("reset_all", session.is_dirty)
    assert msg == "Already at default."

    # When key is reset while already matching default, it stays clean
    session.reset_key("base", "KEY_B")
    assert session.is_dirty is False
    msg_key = decide_reset_status_message("reset_key", session.is_dirty, "KEY_B")
    assert msg_key == "Already at default."

    # When key is modified, resetting it makes is_dirty False if back to original default!
    session.set_family("base", "KEY_B", ["ሸ", "ሹ", "ሺ", "ሻ", "ሼ", "ሽ", "ሾ"])
    assert session.is_dirty is True
    session.reset_key("base", "KEY_B")
    assert session.is_dirty is False
    assert decide_reset_status_message("reset_key", session.is_dirty, "KEY_B") == "Already at default."


def test_decide_panel_state_family_entry():
    entry = ["በ", "ቡ", "ቢ", "ባ", "ቤ", "ብ", "ቦ"]
    state = decide_panel_state("base", "KEY_B", entry)
    assert state.title == "B (KEY_B) - Normal Layer"
    assert state.layer_display == "Normal Layer"
    assert state.entry_type == "family"
    assert state.actions == ["replace_family", "clear_key", "reset_key"]
    assert state.button_labels == {
        "replace_family": "Replace whole family",
        "clear_key": "Clear key",
        "reset_key": "Reset key to default",
    }
    assert state.show_forms is True


def test_decide_panel_state_direct_char():
    state = decide_panel_state("base", "KEY_1", "1")
    assert state.title == "1 (KEY_1) - Normal Layer"
    assert state.layer_display == "Normal Layer"
    assert state.entry_type == "direct"
    assert state.actions == ["change", "clear_key", "reset_key"]
    assert state.button_labels == {
        "change": "Change",
        "clear_key": "Clear key",
        "reset_key": "Reset key to default",
    }
    assert state.show_forms is False


def test_decide_panel_state_empty_entry_normal():
    state = decide_panel_state("base", "KEY_Z", None)
    assert state.title == "Z (KEY_Z) - Normal Layer"
    assert state.layer_display == "Normal Layer"
    assert state.entry_type == "empty"
    assert state.actions == ["assign_family", "assign_character"]
    assert state.button_labels == {
        "assign_family": "Assign a family",
        "assign_character": "Assign a character",
    }
    assert state.show_forms is False


def test_decide_panel_state_empty_entry_shift():
    state = decide_panel_state("shift", "KEY_X", None)
    assert state.title == "X (KEY_X) - Shift Layer"
    assert state.layer_display == "Shift Layer"
    assert state.entry_type == "empty"
    assert state.actions == ["assign_family", "assign_character"]
    assert state.button_labels == {
        "assign_family": "Assign a family",
        "assign_character": "Assign a character",
    }
    assert state.show_forms is False


def test_decide_panel_state_shift_family():
    entry = ["ሸ", "ሹ", "ሺ", "ሻ", "ሼ", "ሽ", "ሾ"]
    state = decide_panel_state("shift", "KEY_S", entry)
    assert state.title == "S (KEY_S) - Shift Layer"
    assert state.layer_display == "Shift Layer"
    assert state.entry_type == "family"
    assert state.actions == ["replace_family", "clear_key", "reset_key"]
    assert state.show_forms is True


def test_decide_panel_state_explicit_label():
    state = decide_panel_state("base", "KEY_TAB", None, label="Tab")
    assert state.title == "Tab (KEY_TAB) - Normal Layer"


