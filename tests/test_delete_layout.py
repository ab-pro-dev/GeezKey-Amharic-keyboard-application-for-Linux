"""Unit tests for layout deletion operations."""

from __future__ import annotations

import json
from pathlib import Path

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib
import pytest

from geezkey.core.config_manager import ConfigManager
from geezkey.core.layout_manager import (
    BUILTIN_LAYOUT_NAMES,
    delete_layout,
    get_active_layout,
    is_builtin_layout,
    set_active_layout,
)

SAMPLE_V2_LAYOUT = {
    "schema_version": 2,
    "name": "Custom Test Layout",
    "description": "Test layout",
    "vowels": {
        "KEY_A": 3,
        "KEY_U": 1,
        "KEY_I": 2,
        "KEY_E": 4,
        "KEY_O": 6,
    },
    "double_press": {},
    "standalone_vowels": ["አ", "ኡ", "ኢ", "ኣ", "ኤ", "እ", "ኦ"],
    "layers": {
        "base": {
            "KEY_B": ["በ", "ቡ", "ቢ", "ባ", "ቤ", "ብ", "ቦ"],
            "KEY_1": "1",
        },
        "shift": {
            "KEY_E": "እ",
        },
    },
}


def test_delete_inactive_custom_layout_removes_from_disk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    save_res = cm.save_layout("custom_to_delete", SAMPLE_V2_LAYOUT)
    assert save_res.ok is True
    target_path = cm.layouts_dir / "custom_to_delete.json"
    assert target_path.is_file()

    # Mock Gio.File.trash to simulate moving file to trash (unlinking)
    def mock_trash(self: Gio.File, cancellable: Gio.Cancellable | None = None) -> bool:
        p = Path(self.get_path())
        if p.exists():
            p.unlink()
        return True

    monkeypatch.setattr(Gio.File, "trash", mock_trash)

    res = delete_layout(cm, "custom_to_delete")
    assert res.ok is True
    assert res.message == "Layout 'custom_to_delete' deleted"
    assert not target_path.exists()


def test_delete_with_json_extension(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    cm.save_layout("custom_ext", SAMPLE_V2_LAYOUT)
    target_path = cm.layouts_dir / "custom_ext.json"
    assert target_path.is_file()

    monkeypatch.setattr(
        Gio.File,
        "trash",
        lambda self, cancellable=None: (Path(self.get_path()).unlink() or True),
    )

    res = delete_layout(cm, "custom_ext.json")
    assert res.ok is True
    assert res.message == "Layout 'custom_ext' deleted"
    assert not target_path.exists()


def test_delete_active_layout_is_refused(tmp_path: Path) -> None:
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    cm.save_layout("my_active", SAMPLE_V2_LAYOUT)
    set_res = set_active_layout(cm, "my_active")
    assert set_res.ok is True
    assert get_active_layout(cm) == "my_active"

    target_path = cm.layouts_dir / "my_active.json"
    assert target_path.is_file()

    res = delete_layout(cm, "my_active")
    assert res.ok is False
    assert (
        res.message
        == "The active layout cannot be deleted. Switch to another layout first."
    )
    # File must remain untouched
    assert target_path.is_file()


def test_delete_builtin_default_is_refused(tmp_path: Path) -> None:
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    # Switch active layout away from "default" to "other"
    cm.save_layout("other", SAMPLE_V2_LAYOUT)
    set_active_layout(cm, "other")
    assert get_active_layout(cm) == "other"

    default_file = cm.layouts_dir / "default.json"
    assert default_file.is_file()

    # Attempting to delete "default" must be refused
    res = delete_layout(cm, "default")
    assert res.ok is False
    assert (
        res.message
        == "Built-in layouts cannot be deleted. Use Restore Default instead."
    )
    assert default_file.is_file()

    # Attempting to delete "vowel" must also be refused
    vowel_file = cm.layouts_dir / "vowel.json"
    vowel_file.write_text(json.dumps(SAMPLE_V2_LAYOUT), encoding="utf-8")
    res_vowel = delete_layout(cm, "vowel")
    assert res_vowel.ok is False
    assert (
        res_vowel.message
        == "Built-in layouts cannot be deleted. Use Restore Default instead."
    )
    assert vowel_file.is_file()


def test_is_builtin_layout_helper() -> None:
    assert is_builtin_layout("default") is True
    assert is_builtin_layout("default.json") is True
    assert is_builtin_layout("vowel") is True
    assert is_builtin_layout("vowel.json") is True
    assert is_builtin_layout("custom") is False
    assert is_builtin_layout("") is False
    assert is_builtin_layout(None) is False


def test_path_traversal_and_invalid_names_refused(tmp_path: Path) -> None:
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    bad_names = [
        "../foo",
        "a/b",
        "",
        "   ",
        "../../etc/passwd",
        "sub/dir",
        "a\\b",
        "test\x00null",
    ]
    for bad in bad_names:
        res = delete_layout(cm, bad)
        assert res.ok is False
        assert "Invalid or unsafe" in res.message


def test_trashing_failure_reports_error_and_leaves_file_in_place(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    cm.save_layout("doomed", SAMPLE_V2_LAYOUT)
    target_path = cm.layouts_dir / "doomed.json"
    assert target_path.is_file()

    # Mock Gio.File.trash to raise GLib.GError
    def mock_trash_error(
        self: Gio.File, cancellable: Gio.Cancellable | None = None
    ) -> bool:
        raise GLib.GError("Simulated disk error or trash failure")

    monkeypatch.setattr(Gio.File, "trash", mock_trash_error)

    res = delete_layout(cm, "doomed")
    assert res.ok is False
    assert "Failed to move layout 'doomed' to trash" in res.message
    assert "Simulated disk error" in res.message
    # File must NOT be deleted
    assert target_path.is_file()


def test_trashing_returns_false_reports_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    cm.save_layout("doomed_false", SAMPLE_V2_LAYOUT)
    target_path = cm.layouts_dir / "doomed_false.json"
    assert target_path.is_file()

    # Mock Gio.File.trash to return False without raising
    monkeypatch.setattr(Gio.File, "trash", lambda self, cancellable=None: False)

    res = delete_layout(cm, "doomed_false")
    assert res.ok is False
    assert "Failed to move layout 'doomed_false' to trash" in res.message
    assert target_path.is_file()


def test_delete_symlinked_layout_refused(tmp_path: Path) -> None:
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    outside_file = tmp_path / "outside.json"
    outside_file.write_text(json.dumps(SAMPLE_V2_LAYOUT), encoding="utf-8")

    symlink_path = cm.layouts_dir / "sym_layout.json"
    symlink_path.symlink_to(outside_file)

    res = delete_layout(cm, "sym_layout")
    assert res.ok is False
    assert "symlinked" in res.message.lower()
    # Target outside must be untouched
    assert outside_file.is_file()
    assert symlink_path.is_symlink()


def test_delete_nonexistent_layout_fails(tmp_path: Path) -> None:
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    res = delete_layout(cm, "ghost_layout")
    assert res.ok is False
    assert "does not exist" in res.message.lower()
