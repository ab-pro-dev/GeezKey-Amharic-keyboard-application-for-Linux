import pytest

from geezkey.services import shortcut_service
from geezkey.services.shortcut_service import (
    backup_current_binding,
    detect_conflict,
    get_current_bindings,
    normalize_binding,
    parse_gsettings_list,
    restore_binding,
    set_binding,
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


def test_normalize_binding():
    assert normalize_binding("<Control>space") == "ctrl+space"
    assert normalize_binding("Control+space") == "ctrl+space"
    assert normalize_binding("ctrl+space") == "ctrl+space"
    assert normalize_binding("<Primary>space") == "ctrl+space"
    assert normalize_binding("<Shift><Control>A") == "ctrl+shift+a"
    assert normalize_binding("Control+Shift+a") == "ctrl+shift+a"


def test_get_current_bindings_mocked(monkeypatch):
    def fake_runner(args):
        # args: ['get', schema, key]
        schema, key = args[1], args[2]
        if schema == "org.gnome.desktop.wm.keybindings":
            return 0, REAL_EMPTY_OUTPUT, ""
        if schema == "org.freedesktop.ibus.general.hotkey" and key == "trigger":
            return 0, REAL_IBUS_TRIGGER_OUTPUT, ""
        return 1, "", "No such schema"

    monkeypatch.setattr(shortcut_service, "_gsettings_runner", fake_runner)

    bindings = get_current_bindings()
    assert bindings[("org.gnome.desktop.wm.keybindings", "switch-input-source")] == []
    assert (
        bindings[("org.gnome.desktop.wm.keybindings", "switch-input-source-backward")]
        == []
    )
    assert (
        "Control+space"
        in bindings[("org.freedesktop.ibus.general.hotkey", "trigger")]
    )
    # Also accessible by string key
    assert (
        "Control+space"
        in bindings["org.freedesktop.ibus.general.hotkey trigger"]
    )
    assert "Control+space" in bindings["trigger"]


def test_detect_conflict_finds_ctrl_space_conflict(monkeypatch):
    def fake_runner(args):
        schema, key = args[1], args[2]
        if schema == "org.freedesktop.ibus.general.hotkey" and key == "trigger":
            return 0, REAL_IBUS_TRIGGER_OUTPUT, ""
        return 0, REAL_EMPTY_OUTPUT, ""

    monkeypatch.setattr(shortcut_service, "_gsettings_runner", fake_runner)

    conflicts = detect_conflict("<Control>space")
    assert len(conflicts) > 0
    assert any("Control+space" in c for c in conflicts)
    assert any("org.freedesktop.ibus.general.hotkey" in c for c in conflicts)


def test_detect_conflict_unused_binding_returns_empty(monkeypatch):
    def fake_runner(args):
        schema, key = args[1], args[2]
        if schema == "org.freedesktop.ibus.general.hotkey" and key == "trigger":
            return 0, REAL_IBUS_TRIGGER_OUTPUT, ""
        return 0, REAL_EMPTY_OUTPUT, ""

    monkeypatch.setattr(shortcut_service, "_gsettings_runner", fake_runner)

    conflicts = detect_conflict("<Control><Shift>a")
    assert conflicts == []


def test_set_binding_rejects_disallowed_keys():
    # Attempting to write arbitrary schema or key
    ok, err = set_binding("org.gnome.desktop.background", "picture-uri", "evil")
    assert ok is False
    assert "not allowed" in err

    ok2, err2 = set_binding("org.gnome.desktop.wm.keybindings", "close", "['<Alt>F4']")
    assert ok2 is False
    assert "not allowed" in err2


def test_set_binding_success_and_failure(monkeypatch):
    calls = []

    def fake_runner(args):
        calls.append(args)
        if "fail" in args[3]:
            return 1, "", "gsettings: error updating key"
        return 0, "", ""

    monkeypatch.setattr(shortcut_service, "_gsettings_runner", fake_runner)

    # Success path
    ok, err = set_binding(
        "org.gnome.desktop.wm.keybindings", "switch-input-source", "['<Control>space']"
    )
    assert ok is True
    assert err == ""
    assert calls[-1] == [
        "set",
        "org.gnome.desktop.wm.keybindings",
        "switch-input-source",
        "['<Control>space']",
    ]

    # Failure path without raising
    ok_fail, err_fail = set_binding(
        "org.gnome.desktop.wm.keybindings", "switch-input-source", "fail"
    )
    assert ok_fail is False
    assert "error updating" in err_fail


def test_backup_and_restore_binding_round_trip(monkeypatch):
    store = {
        ("org.gnome.desktop.wm.keybindings", "switch-input-source"): "@as []",
    }

    def fake_runner(args):
        cmd = args[0]
        schema, key = args[1], args[2]
        if cmd == "get":
            val = store.get((schema, key), "")
            return (0, val, "") if val else (1, "", "key not found")
        if cmd == "set":
            store[(schema, key)] = args[3]
            return 0, "", ""
        return 1, "", "unknown command"

    monkeypatch.setattr(shortcut_service, "_gsettings_runner", fake_runner)

    schema = "org.gnome.desktop.wm.keybindings"
    key = "switch-input-source"

    # Backup original
    backed_up = backup_current_binding(schema, key)
    assert backed_up == "@as []"

    # Set new binding
    ok, err = set_binding(schema, key, "['<Control>space']")
    assert ok is True
    assert store[(schema, key)] == "['<Control>space']"

    # Restore from backup
    restored_ok, restore_err = restore_binding(schema, key, backed_up)
    assert restored_ok is True
    assert store[(schema, key)] == "@as []"
