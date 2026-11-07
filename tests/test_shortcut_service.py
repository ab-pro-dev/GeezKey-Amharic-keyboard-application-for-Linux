import pytest

from geezkey.services import shortcut_service
from geezkey.services.shortcut_service import (
    backup_current_binding,
    detect_conflict,
    get_current_bindings,
    get_gsettings_runner,
    normalize_accelerator,
    normalize_binding,
    parse_gsettings_list,
    restore_binding,
    set_binding,
    set_gsettings_runner,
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


def test_normalize_accelerator_valid_cases():
    cases = [
        ("<Control>space", "<Control>space"),
        ("Ctrl+Space", "<Control>space"),
        ("ctrl+alt+space", "<Control><Alt>space"),
        ("Super+Space", "<Super>space"),
        ("Win+space", "<Super>space"),
        ("Shift+F1", "<Shift>F1"),
        ("alt+ctrl+space", "<Control><Alt>space"),
        ("win+alt+ctrl+shift+space", "<Super><Control><Alt><Shift>space"),
        ("Meta+Space", "<Super>space"),
        ("CTRL+SPACE", "<Control>space"),
        ("Ctrl+a", "<Control>a"),
        ("Alt+Shift_L", "<Alt>Shift_L"),
        ("Ctrl++", "<Control>plus"),
        ("<Control>plus", "<Control>plus"),
    ]
    for inp, expected in cases:
        ok, res = normalize_accelerator(inp)
        assert ok is True, f"Expected success for '{inp}', got {res}"
        assert res == expected, f"For '{inp}', expected '{expected}', got '{res}'"


def test_normalize_accelerator_invalid_cases():
    invalid_cases = [
        ("", "cannot be empty"),
        ("   ", "cannot be empty"),
        ("Ctrl", "must include a key"),
        ("<Control><Alt>", "must include a key"),
        ("Ctrl+Control+space", "Duplicate modifier"),
        ("<Control><Ctrl>space", "Duplicate modifier"),
        ("win+super+space", "Duplicate modifier"),
        ("Ctrl+foobar", "Unknown key name"),
        ("Ctrl+a+b", "cannot contain multiple keys"),
    ]
    for inp, err_substr in invalid_cases:
        ok, res = normalize_accelerator(inp)
        assert ok is False, f"Expected failure for '{inp}', got {res}"
        assert err_substr in res, f"Expected '{err_substr}' in '{res}'"


def test_detect_conflict_ignores_managed_key_holding_proposed_value(monkeypatch):
    """The conflict check must ignore the key GeezKey manages when it holds the proposed value."""
    def fake_runner(args):
        schema, key = args[1], args[2]
        if schema == "org.gnome.desktop.wm.keybindings" and key == "switch-input-source":
            return 0, "['<Control>space']", ""
        if schema == "org.gnome.desktop.wm.keybindings" and key == "switch-input-source-backward":
            return 0, "@as []", ""
        if schema == "org.freedesktop.ibus.general.hotkey" and key == "trigger":
            return 0, "@as []", ""
        return 0, "@as []", ""

    monkeypatch.setattr(shortcut_service, "_gsettings_runner", fake_runner)

    # Proposed <Control>space already matches switch-input-source; must NOT report conflict with itself
    conflicts = detect_conflict("<Control>space")
    assert conflicts == []


def test_detect_conflict_still_flags_ibus_and_other_keys(monkeypatch):
    """Real conflicts with IBus trigger or other keybindings must still be flagged."""
    def fake_runner(args):
        schema, key = args[1], args[2]
        if schema == "org.gnome.desktop.wm.keybindings" and key == "switch-input-source":
            return 0, "@as []", ""
        if schema == "org.gnome.desktop.wm.keybindings" and key == "switch-input-source-backward":
            return 0, "['<Control>space']", ""
        if schema == "org.freedesktop.ibus.general.hotkey" and key == "trigger":
            return 0, "['Control+space']", ""
        return 0, "@as []", ""

    monkeypatch.setattr(shortcut_service, "_gsettings_runner", fake_runner)

    conflicts = detect_conflict("<Control>space")
    assert len(conflicts) == 2
    assert any("switch-input-source-backward" in c for c in conflicts)
    assert any("org.freedesktop.ibus.general.hotkey" in c for c in conflicts)


def test_set_and_get_gsettings_runner():
    """Verify that get_gsettings_runner and set_gsettings_runner properly manage runner injection."""
    called = []

    def mock_runner(args):
        called.append(args)
        return 0, "@as []", ""

    set_gsettings_runner(mock_runner)
    try:
        assert get_gsettings_runner() is mock_runner
        get_current_bindings()
        assert len(called) >= 1
    finally:
        set_gsettings_runner(None)

