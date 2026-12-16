"""Legacy shortcut backup parsing and restoration helpers.

GeezKey no longer reads or modifies desktop input-source switching shortcuts.
This module only provides helpers to restore a legacy ``shortcuts_backup``
entry from an older config.json if one is present and non-empty.
"""

from __future__ import annotations

ALLOWED_LEGACY_KEYS = frozenset({
    ("org.gnome.desktop.wm.keybindings", "switch-input-source"),
    ("org.gnome.desktop.wm.keybindings", "switch-input-source-backward"),
    ("org.freedesktop.ibus.general.hotkey", "trigger"),
    ("org.freedesktop.ibus.general.hotkey", "triggers"),
})


def parse_gsettings_list(val_str: str) -> list[str]:
    """Safely parse gsettings list output into a list of strings."""
    cleaned = val_str.strip()
    if not cleaned or cleaned in ("@as []", "[]"):
        return []

    if cleaned.startswith("@as [") and cleaned.endswith("]"):
        cleaned = cleaned[4:]

    if cleaned.startswith("[") and cleaned.endswith("]"):
        content = cleaned[1:-1].strip()
        if not content:
            return []

        items: list[str] = []
        for part in content.split(","):
            part = part.strip()
            if (part.startswith("'") and part.endswith("'")) or (
                part.startswith('"') and part.endswith('"')
            ):
                items.append(part[1:-1])
            elif part:
                items.append(part)
        return items

    return [cleaned]


def restore_legacy_backup_entry(
    key_schema: str, key_name: str, raw_value: str
) -> tuple[bool, str]:
    """Restore a single backed-up key using Gio.Settings (no gsettings CLI).

    Never raises; returns (success, message).
    """
    if (key_schema, key_name) not in ALLOWED_LEGACY_KEYS:
        return False, f"Unsupported legacy backup key: {key_schema} {key_name}"

    try:
        from gi.repository import Gio

        schema_source = Gio.SettingsSchemaSource.get_default()
        if schema_source is None or schema_source.lookup(key_schema, True) is None:
            return False, f"Settings schema '{key_schema}' not available on this desktop"

        settings = Gio.Settings.new(key_schema)
        items = parse_gsettings_list(raw_value)
        if not items:
            settings.reset(key_name)
        else:
            settings.set_strv(key_name, items)
        Gio.Settings.sync()
        return True, f"Restored {key_schema} {key_name}"
    except Exception as exc:
        return False, f"Failed to restore {key_schema} {key_name}: {exc}"
