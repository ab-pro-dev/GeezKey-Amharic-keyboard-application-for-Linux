"""Unit tests for autostart service (XDG desktop entry management)."""

from pathlib import Path
from unittest.mock import patch

from geezkey.services.autostart_service import (
    disable_autostart,
    enable_autostart,
    get_python_executable,
    is_autostart_enabled,
)


def test_enable_autostart_creates_file_with_correct_content(tmp_path: Path):
    target = tmp_path / "autostart" / "geezkey.desktop"
    custom_python = "/opt/custom_venv/bin/python"

    success, msg = enable_autostart(target_path=target, python_exec=custom_python)

    assert success is True
    assert "Autostart enabled" in msg
    assert target.is_file()

    content = target.read_text(encoding="utf-8")
    assert "[Desktop Entry]" in content
    assert "Type=Application" in content
    assert "Name=GeezKey" in content
    assert f"Exec={custom_python} -m geezkey.main" in content
    assert "Hidden=false" in content
    assert "X-GNOME-Autostart-enabled=true" in content


def test_enable_autostart_idempotent(tmp_path: Path):
    target = tmp_path / "geezkey.desktop"
    custom_python = "/opt/custom_venv/bin/python"

    ok1, _ = enable_autostart(target_path=target, python_exec=custom_python)
    content1 = target.read_text(encoding="utf-8")

    ok2, _ = enable_autostart(target_path=target, python_exec=custom_python)
    content2 = target.read_text(encoding="utf-8")

    assert ok1 is True
    assert ok2 is True
    assert content1 == content2
    assert content2.count("[Desktop Entry]") == 1


def test_disable_autostart_removes_file(tmp_path: Path):
    target = tmp_path / "geezkey.desktop"

    enable_autostart(target_path=target)
    assert target.is_file()

    success, msg = disable_autostart(target_path=target)
    assert success is True
    assert "Autostart disabled" in msg
    assert not target.exists()


def test_disable_autostart_missing_file_no_error(tmp_path: Path):
    target = tmp_path / "nonexistent.desktop"
    assert not target.exists()

    success, msg = disable_autostart(target_path=target)
    assert success is True
    assert "already disabled" in msg


def test_is_autostart_enabled_reflects_both_states(tmp_path: Path):
    target = tmp_path / "geezkey.desktop"

    assert is_autostart_enabled(target_path=target) is False

    enable_autostart(target_path=target)
    assert is_autostart_enabled(target_path=target) is True

    disable_autostart(target_path=target)
    assert is_autostart_enabled(target_path=target) is False


def test_enable_autostart_creates_missing_directories(tmp_path: Path):
    nested_target = tmp_path / "nested" / "deep" / "autostart" / "geezkey.desktop"
    assert not nested_target.parent.exists()

    success, _ = enable_autostart(target_path=nested_target)
    assert success is True
    assert nested_target.is_file()


def test_enable_autostart_never_raises_on_failure(tmp_path: Path):
    invalid_target = tmp_path / "unwriteable_dir"
    invalid_target.mkdir()
    # Passing a directory path as the file path causes an OSError on write_text
    success, err = enable_autostart(target_path=invalid_target)
    assert success is False
    assert "Failed to enable autostart" in err


def test_disable_autostart_never_raises_on_failure():
    with patch("geezkey.services.autostart_service.Path.is_file", side_effect=OSError("disk error")):
        success, err = disable_autostart(target_path=Path("/some/path"))
        assert success is False
        assert "Failed to disable autostart" in err


def test_get_python_executable_prefers_custom_or_venv():
    custom = "/custom/python"
    assert get_python_executable(custom) == custom

    default_exec = get_python_executable()
    assert isinstance(default_exec, str)
    assert len(default_exec) > 0
