"""Unit tests for legacy shortcut backup parsing and restoration."""

from geezkey.services.shortcut_service import (
    parse_gsettings_list,
    restore_legacy_backup_entry,
)

REAL_IBUS_TRIGGER_OUTPUT = (
    "['Control+space', 'Zenkaku_Hankaku', 'Alt+Kanji', 'Alt+grave', 'Hangul', 'Alt+Release+Alt_R']"
)
REAL_EMPTY_OUTPUT = "@as []"
REAL_SUPER_SPACE_OUTPUT = "['<Super>space']"


def test_parse_gsettings_list():
    assert parse_gsettings_list(REAL_EMPTY_OUTPUT) == []
    assert parse_gsettings_list("[]") == []
    assert parse_gsettings_list(REAL_SUPER_SPACE_OUTPUT) == ["<Super>space"]

    parsed = parse_gsettings_list(REAL_IBUS_TRIGGER_OUTPUT)
    assert len(parsed) == 6
    assert parsed[0] == "Control+space"
    assert parsed[3] == "Alt+grave"


def test_restore_legacy_backup_entry_rejects_disallowed_keys():
    ok, msg = restore_legacy_backup_entry(
        "org.gnome.desktop.background", "picture-uri", "''"
    )
    assert ok is False
    assert "Unsupported legacy backup key" in msg
