"""Unit tests for Shortcuts page logic and backup management."""

from pathlib import Path
import json

from geezkey.app.shortcuts_page import (
    apply_shortcut,
    can_apply_shortcut,
    clear_shortcut_backup,
    format_confirmation_message,
    load_shortcut_backup,
    restore_shortcut_default,
    save_shortcut_backup,
)
from geezkey.core.config_manager import ConfigManager
from geezkey.services import shortcut_service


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


def test_clear_shortcut_backup(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    schema = "org.gnome.desktop.wm.keybindings"
    key = "switch-input-source"
    save_shortcut_backup(cm, schema, key, "@as []")
    assert load_shortcut_backup(cm, schema, key) == "@as []"

    clear_shortcut_backup(cm, schema, key)
    assert load_shortcut_backup(cm, schema, key) is None


def test_apply_shortcut_writes_canonical_form(tmp_path: Path, monkeypatch):
    """Applying 'Ctrl+Space' must write canonical \"['<Control>space']\", never display labels."""
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    calls = []

    def fake_runner(args):
        calls.append(args)
        if args[0] == "get":
            return 0, "@as []", ""
        if args[0] == "set":
            return 0, "", ""
        return 1, "", "unknown"

    monkeypatch.setattr(shortcut_service, "_gsettings_runner", fake_runner)

    # User types display style "Ctrl+Space"
    ok, canonical = apply_shortcut(cm, "Ctrl+Space")
    assert ok is True
    assert canonical == "<Control>space"

    set_calls = [c for c in calls if c[0] == "set"]
    assert len(set_calls) == 1
    # Check that value passed to gsettings set is ['<Control>space'], NOT ['Ctrl+Space']
    assert set_calls[0] == [
        "set",
        "org.gnome.desktop.wm.keybindings",
        "switch-input-source",
        "['<Control>space']",
    ]


def test_first_apply_stores_original_empty_list_and_second_preserves_it(
    tmp_path: Path, monkeypatch
):
    """First apply preserves original (even empty list @as []); subsequent applies do not overwrite."""
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    gsettings_store = {
        ("org.gnome.desktop.wm.keybindings", "switch-input-source"): "@as []",
    }

    def fake_runner(args):
        cmd = args[0]
        schema, key = args[1], args[2]
        if cmd == "get":
            val = gsettings_store.get((schema, key), "")
            return 0, val, ""
        if cmd == "set":
            gsettings_store[(schema, key)] = args[3]
            return 0, "", ""
        return 1, "", "unknown"

    monkeypatch.setattr(shortcut_service, "_gsettings_runner", fake_runner)

    schema = "org.gnome.desktop.wm.keybindings"
    key = "switch-input-source"

    # First apply
    ok1, _ = apply_shortcut(cm, "Ctrl+Space")
    assert ok1 is True
    assert gsettings_store[(schema, key)] == "['<Control>space']"
    assert load_shortcut_backup(cm, schema, key) == "@as []"

    # Second apply with a different shortcut
    ok2, _ = apply_shortcut(cm, "<Control><Alt>space")
    assert ok2 is True
    assert gsettings_store[(schema, key)] == "['<Control><Alt>space']"
    # Backup MUST still be the original @as [], NOT ['<Control>space']
    assert load_shortcut_backup(cm, schema, key) == "@as []"


def test_restore_default_restores_empty_list_and_clears_backup(
    tmp_path: Path, monkeypatch
):
    """Restore Default restores exactly the backed up empty list and clears the backup."""
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    schema = "org.gnome.desktop.wm.keybindings"
    key = "switch-input-source"
    save_shortcut_backup(cm, schema, key, "@as []")

    gsettings_store = {
        (schema, key): "['<Control>space']",
    }

    def fake_runner(args):
        cmd = args[0]
        s, k = args[1], args[2]
        if cmd == "get":
            return 0, gsettings_store.get((s, k), ""), ""
        if cmd == "set":
            gsettings_store[(s, k)] = args[3]
            return 0, "", ""
        return 1, "", "unknown"

    monkeypatch.setattr(shortcut_service, "_gsettings_runner", fake_runner)

    ok, msg = restore_shortcut_default(cm, schema, key)
    assert ok is True
    assert "Restored" in msg
    assert gsettings_store[(schema, key)] == "@as []"
    assert load_shortcut_backup(cm, schema, key) is None


def test_restore_with_no_backup_changes_nothing(tmp_path: Path, monkeypatch):
    """When no backup exists, restore does nothing and never calls gsettings set/reset."""
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    schema = "org.gnome.desktop.wm.keybindings"
    key = "switch-input-source"

    set_called = []

    def fake_runner(args):
        if args[0] == "set":
            set_called.append(args)
        return 0, "@as []", ""

    monkeypatch.setattr(shortcut_service, "_gsettings_runner", fake_runner)

    ok, msg = restore_shortcut_default(cm, schema, key)
    assert ok is False
    assert msg == "Nothing to restore"
    assert len(set_called) == 0

