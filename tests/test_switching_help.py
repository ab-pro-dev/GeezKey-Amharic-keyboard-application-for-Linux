"""Unit tests for Switching help, legacy backup restore, and system-write removal."""

from __future__ import annotations

import json
from pathlib import Path
import re

import pytest

from geezkey.app.switching_help import (
    SWITCHING_HELP_TEXT,
    SWITCHING_HELP_TITLE,
    detect_keyboard_settings_command,
    has_nonempty_shortcuts_backup,
    open_keyboard_settings,
    restore_legacy_shortcuts_backup,
)
from geezkey.core.config_manager import ConfigManager

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_detect_keyboard_settings_command():
    def fake_which_all(cmd: str) -> str | None:
        return f"/usr/bin/{cmd}"

    assert detect_keyboard_settings_command("ubuntu:GNOME", fake_which_all) == [
        "gnome-control-center",
        "keyboard",
    ]
    assert detect_keyboard_settings_command("GNOME", fake_which_all) == [
        "gnome-control-center",
        "keyboard",
    ]
    assert detect_keyboard_settings_command("X-Cinnamon", fake_which_all) == [
        "cinnamon-settings",
        "keyboard",
    ]
    assert detect_keyboard_settings_command("XFCE", fake_which_all) == [
        "xfce4-keyboard-settings"
    ]
    assert detect_keyboard_settings_command("KDE", fake_which_all) == [
        "systemsettings",
        "kcm_keyboard",
    ]
    assert detect_keyboard_settings_command("GNOME", lambda _c: None) is None


def test_open_keyboard_settings_handles_missing_safely():
    ok, msg = open_keyboard_settings(["nonexistent-geezkey-settings-tool-xyz"])
    assert ok is False
    assert "Could not open keyboard settings" in msg

    ok_none, _ = open_keyboard_settings([])
    assert ok_none is False


def test_has_nonempty_shortcuts_backup(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    # Absent
    assert has_nonempty_shortcuts_backup(cm) is False

    # Present and empty {}
    cm.config_file.write_text(
        json.dumps({"current_layout": "vowel", "shortcuts_backup": {}}),
        encoding="utf-8",
    )
    assert has_nonempty_shortcuts_backup(cm) is False

    # Present and non-empty
    cm.config_file.write_text(
        json.dumps(
            {
                "current_layout": "vowel",
                "shortcuts_backup": {
                    "org.gnome.desktop.wm.keybindings switch-input-source": "['<Super>space']"
                },
            }
        ),
        encoding="utf-8",
    )
    assert has_nonempty_shortcuts_backup(cm) is True


def test_restore_legacy_shortcuts_backup_clears_key(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    cm.config_file.write_text(
        json.dumps(
            {
                "current_layout": "vowel",
                "shortcuts_backup": {
                    "org.gnome.desktop.wm.keybindings switch-input-source": "['<Super>space']"
                },
            }
        ),
        encoding="utf-8",
    )

    calls: list[tuple[str, str, str]] = []

    def fake_restore(schema: str, key: str, raw: str) -> tuple[bool, str]:
        calls.append((schema, key, raw))
        return True, "ok"

    ok, _msg = restore_legacy_shortcuts_backup(cm, restore_fn=fake_restore)
    assert ok is True
    assert calls == [
        ("org.gnome.desktop.wm.keybindings", "switch-input-source", "['<Super>space']")
    ]

    data = json.loads(cm.config_file.read_text(encoding="utf-8"))
    assert "shortcuts_backup" not in data
    assert has_nonempty_shortcuts_backup(cm) is False


def test_switching_help_removed_sections():
    """Switching help source and UI must not contain the removed input-switching config texts."""
    src = (REPO_ROOT / "src" / "geezkey" / "app" / "switching_help.py").read_text(
        encoding="utf-8"
    )
    removed_texts = [
        "Current System Bindings",
        "GNOME Switch Input Source",
        "IBus Hotkey Triggers",
        "Configure Input Switching Shortcut",
        "Proposed Shortcut",
        "Conflict Status",
        "Apply Shortcut",
    ]
    for txt in removed_texts:
        assert txt not in src, f"Removed text {txt!r} still found in switching_help.py"

    window = (REPO_ROOT / "src/geezkey/app/window.py").read_text()
    assert "ShortcutsPage" not in window
    assert '"shortcuts"' not in window
    assert SWITCHING_HELP_TITLE == "Switching between English and Amharic"
    assert "Super+Space" in SWITCHING_HELP_TEXT


def test_no_system_switching_shortcut_writes_in_src():
    """Fail if src/ writes the switching shortcut via gsettings/dconf set or IBus hotkey writes."""
    src_dir = REPO_ROOT / "src"
    bad_patterns = [
        re.compile(r"""["']gsettings["'].*["']set["']"""),
        re.compile(r"""gsettings\s+set\s+.*switch-input-source"""),
        re.compile(r"""dconf\s+write\s+.*switch-input-source"""),
        re.compile(r"""["']dconf["'].*["']write["']"""),
        re.compile(r"""org\.freedesktop\.ibus\.general\.hotkey.*set"""),
    ]
    for py_file in src_dir.rglob("*.py"):
        content = py_file.read_text(encoding="utf-8")
        for pat in bad_patterns:
            assert not pat.search(content), (
                f"Forbidden switching-shortcut write pattern {pat.pattern!r} in {py_file}"
            )


@pytest.mark.gtk
def test_restore_legacy_button_visibility_in_ui(tmp_path: Path):
    """'Restore my previous system shortcuts' button appears ONLY when shortcuts_backup is non-empty."""
    import gi

    gi.require_version("Gtk", "4.0")
    from geezkey.app.preferences_page import PreferencesPage

    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    # Case 1: empty shortcuts_backup
    cm.config_file.write_text(
        json.dumps({"current_layout": "default", "shortcuts_backup": {}}),
        encoding="utf-8",
    )
    page_empty = PreferencesPage(cm)
    assert page_empty.switching_help.restore_button.get_visible() is False

    # Case 2: non-empty shortcuts_backup
    cm.config_file.write_text(
        json.dumps(
            {
                "current_layout": "default",
                "shortcuts_backup": {
                    "org.gnome.desktop.wm.keybindings switch-input-source": "['<Super>space']"
                },
            }
        ),
        encoding="utf-8",
    )
    page_nonempty = PreferencesPage(cm)
    assert page_nonempty.switching_help.restore_button.get_visible() is True


@pytest.mark.gtk
def test_ctrl_shift_s_does_not_trigger_save():
    from geezkey.app.assignments_page import is_save_shortcut
    from gi.repository import Gdk
    ctrl = Gdk.ModifierType.CONTROL_MASK
    assert is_save_shortcut(Gdk.KEY_s, ctrl)
    assert not is_save_shortcut(Gdk.KEY_S, ctrl | Gdk.ModifierType.SHIFT_MASK)
