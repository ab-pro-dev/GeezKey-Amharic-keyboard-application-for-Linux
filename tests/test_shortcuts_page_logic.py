"""Unit tests for Shortcuts page logic and backup management."""

from pathlib import Path
import json

from geezkey.app.shortcuts_page import (
    can_apply_shortcut,
    format_confirmation_message,
    load_shortcut_backup,
    save_shortcut_backup,
)
from geezkey.core.config_manager import ConfigManager


def test_format_confirmation_message_no_conflicts():
    msg = format_confirmation_message(
        schema="org.gnome.desktop.wm.keybindings",
        key="switch-input-source",
        proposed_value="['<Control>space']",
        conflicts=[],
    )
    assert "org.gnome.desktop.wm.keybindings switch-input-source" in msg
    assert "['<Control>space']" in msg
    assert "No known shortcut conflicts detected" in msg
    assert "Would you like to apply this shortcut?" in msg


def test_format_confirmation_message_with_conflicts():
    conflicts = ["Conflicts with IBus hotkey trigger: Control+space"]
    msg = format_confirmation_message(
        schema="org.gnome.desktop.wm.keybindings",
        key="switch-input-source",
        proposed_value="['<Control>space']",
        conflicts=conflicts,
    )
    assert "⚠️ Potential Conflicts Detected:" in msg
    assert "Conflicts with IBus hotkey trigger: Control+space" in msg
    assert "interfere with existing shortcut triggers" in msg


def test_can_apply_shortcut_empty():
    assert can_apply_shortcut("", ["<Super>space"]) is False
    assert can_apply_shortcut("   ", ["<Super>space"]) is False


def test_can_apply_shortcut_already_bound():
    current = ["<Control>space", "<Super>space"]
    assert can_apply_shortcut("<Control>space", current) is False
    assert can_apply_shortcut(" <Control>space ", current) is False
    assert can_apply_shortcut("<control>space", current) is False


def test_can_apply_shortcut_new_value():
    current = ["<Super>space"]
    assert can_apply_shortcut("<Control>space", current) is True
    assert can_apply_shortcut("<Alt>Shift_L", current) is True


def test_save_and_load_shortcut_backup(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    schema = "org.gnome.desktop.wm.keybindings"
    key = "switch-input-source"
    original_val = "['<Super>space']"

    # Initially None
    assert load_shortcut_backup(cm, schema, key) is None

    # Save backup
    save_shortcut_backup(cm, schema, key, original_val)

    # Load backup
    loaded = load_shortcut_backup(cm, schema, key)
    assert loaded == original_val

    # Verify config.json preserved other content
    with open(cm.config_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert data.get("current_layout") == "default"
    assert data["shortcuts_backup"][f"{schema} {key}"] == original_val


def test_load_shortcut_backup_missing_file(tmp_path: Path):
    cm = ConfigManager(tmp_path / "nonexistent")
    assert load_shortcut_backup(cm, "schema", "key") is None


def test_load_shortcut_backup_corrupted_file(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    cm.config_file.write_text("{bad json: 123", encoding="utf-8")

    assert load_shortcut_backup(cm, "schema", "key") is None


def test_save_shortcut_backup_multiple_keys(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    save_shortcut_backup(cm, "schema1", "key1", "val1")
    save_shortcut_backup(cm, "schema2", "key2", "val2")

    assert load_shortcut_backup(cm, "schema1", "key1") == "val1"
    assert load_shortcut_backup(cm, "schema2", "key2") == "val2"
