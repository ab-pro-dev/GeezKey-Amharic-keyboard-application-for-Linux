"""Desktop switching help and optional recovery for older installations."""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Callable

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk

from geezkey.core.config_manager import ConfigManager, write_private_json
from geezkey.services.shortcut_service import restore_legacy_backup_entry
from geezkey.services.input_source_service import detect_desktop_family

SWITCHING_HELP_TITLE = "Switching between English and Amharic"
SWITCHING_HELP_TEXT = (
    "Use your desktop’s input menu to switch between English and GeezKey. "
    "Many desktops use Super+Space. Check your keyboard settings for the shortcut on your system."
)


def detect_keyboard_settings_command(
    xdg_current_desktop: str | None = None,
    which_fn: Callable[[str], str | None] = shutil.which,
) -> list[str] | None:
    """Return command argv for the desktop's keyboard settings tool, or None if unavailable."""
    desktop = detect_desktop_family(
        None if xdg_current_desktop is None else {"XDG_CURRENT_DESKTOP": xdg_current_desktop}
    )

    candidates: list[list[str]] = []
    if desktop == "gnome":
        candidates.append(["gnome-control-center", "keyboard"])
    elif desktop == "cinnamon":
        candidates.append(["cinnamon-settings", "keyboard"])
    elif desktop == "xfce":
        candidates.append(["xfce4-keyboard-settings"])
    elif desktop == "kde":
        candidates.append(["systemsettings", "kcm_keyboard"])

    for cmd in candidates:
        try:
            if which_fn(cmd[0]) is not None:
                return cmd
        except Exception:
            pass
    return None


def open_keyboard_settings(
    cmd: list[str] | None = None,
) -> tuple[bool, str]:
    """Start the desktop's keyboard settings tool without a shell. Never raises."""
    if cmd is None:
        cmd = detect_keyboard_settings_command()
    if not cmd:
        return False, "No desktop keyboard settings tool found."

    try:
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True, f"Opened {' '.join(cmd)}"
    except Exception as exc:
        return False, f"Could not open keyboard settings: {exc}"


def has_nonempty_shortcuts_backup(config_manager: ConfigManager) -> bool:
    """Return True if config.json has a non-empty legacy shortcuts_backup dict."""
    if not config_manager.config_file.is_file():
        return False
    try:
        with open(config_manager.config_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            backups = data.get("shortcuts_backup")
            return isinstance(backups, dict) and len(backups) > 0
    except Exception:
        pass
    return False


def restore_legacy_shortcuts_backup(
    config_manager: ConfigManager,
    restore_fn: Callable[[str, str, str], tuple[bool, str]] = restore_legacy_backup_entry,
) -> tuple[bool, str]:
    """Restore any legacy shortcuts_backup entries and remove the backup key.

    Never raises; returns (success, message).
    """
    if not config_manager.config_file.is_file():
        return False, "Nothing to restore"

    try:
        with open(config_manager.config_file, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        return False, f"Could not read config: {exc}"

    if not isinstance(data, dict):
        return False, "Nothing to restore"

    backups = data.get("shortcuts_backup")
    if not isinstance(backups, dict) or len(backups) == 0:
        return False, "Nothing to restore"

    errors: list[str] = []
    for entry_key, raw_val in list(backups.items()):
        if not isinstance(entry_key, str) or " " not in entry_key:
            continue
        schema, key_name = entry_key.split(" ", 1)
        ok, msg = restore_fn(schema, key_name, str(raw_val))
        if not ok:
            errors.append(msg)

    # Clear the backup key from config.json
    data.pop("shortcuts_backup", None)
    try:
        write_private_json(config_manager.config_file, data, dir=config_manager.config_dir)
    except Exception as exc:
        return False, f"Failed to update config: {exc}"

    if errors:
        return True, f"Cleared backup ({'; '.join(errors)})"
    return True, "Restored your previous system shortcuts"


class SwitchingHelp(Gtk.Box):
    """Only launch settings or restore a previous backup on an explicit click."""

    def __init__(self, config_manager: ConfigManager):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self.config_manager = config_manager
        self.append(Gtk.Label(label=SWITCHING_HELP_TEXT, wrap=True, xalign=0))
        self.settings_button = Gtk.Button(label="Open Keyboard Settings", halign=Gtk.Align.START)
        self.settings_button.set_visible(detect_keyboard_settings_command() is not None)
        self.settings_button.connect("clicked", self._open_settings)
        self.append(self.settings_button)

        self.restore_button = Gtk.Button(halign=Gtk.Align.START)
        self.restore_button.set_child(Gtk.Label(label="Restore previous system shortcuts", wrap=True))
        self.restore_button.set_visible(has_nonempty_shortcuts_backup(config_manager))
        self.restore_button.connect("clicked", self._restore)
        self.append(self.restore_button)
        self.status = Gtk.Label(xalign=0, wrap=True, visible=False)
        self.append(self.status)

    def _open_settings(self, _button):
        ok, message = open_keyboard_settings()
        self.status.set_text(message)
        self.status.set_visible(not ok)

    def _restore(self, _button):
        ok, message = restore_legacy_shortcuts_backup(self.config_manager)
        self.status.set_text(message)
        self.status.set_visible(True)
        self.restore_button.set_visible(not ok)
