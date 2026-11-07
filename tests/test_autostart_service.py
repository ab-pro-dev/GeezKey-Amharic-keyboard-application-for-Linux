"""Unit tests for autostart service (XDG desktop entry management)."""

from pathlib import Path
from unittest.mock import patch
import pytest

from geezkey.services.autostart_service import (
    MARKER_LINE,
    disable_autostart,
    enable_autostart,
    get_python_executable,
    is_autostart_enabled,
    quote_exec_path,
)


def test_enable_autostart_creates_file_ending_with_minimized(tmp_path: Path):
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
    assert "Comment=Customizable Amharic keyboard" in content
    assert f"Exec={custom_python} -m geezkey.main --minimized" in content
    assert content.strip().find(f"Exec={custom_python} -m geezkey.main --minimized") != -1
    for line in content.splitlines():
        if line.startswith("Exec="):
            assert line.endswith(" --minimized")
    assert "Terminal=false" in content
    assert "Hidden=false" in content
    assert "X-GNOME-Autostart-enabled=true" in content
    assert MARKER_LINE in content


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


def test_enable_autostart_overwrites_older_marker_file_lacking_flag(tmp_path: Path):
    target = tmp_path / "geezkey.desktop"
    custom_python = "/opt/custom_venv/bin/python"
    older_content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=GeezKey\n"
        f"Exec={custom_python} -m geezkey.main\n"
        "Hidden=false\n"
        f"{MARKER_LINE}\n"
    )
    target.write_text(older_content, encoding="utf-8")
    assert " --minimized" not in target.read_text(encoding="utf-8")

    ok, _ = enable_autostart(target_path=target, python_exec=custom_python)
    assert ok is True

    new_content = target.read_text(encoding="utf-8")
    assert f"Exec={custom_python} -m geezkey.main --minimized" in new_content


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


def test_foreign_file_without_marker_not_deleted_by_disable(tmp_path: Path):
    foreign_file = tmp_path / "geezkey.desktop"
    foreign_content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=OtherApp\n"
        "Exec=/usr/bin/otherapp\n"
    )
    foreign_file.write_text(foreign_content, encoding="utf-8")

    success, msg = disable_autostart(target_path=foreign_file)

    assert success is False
    assert "not managed by GeezKey" in msg
    assert foreign_file.is_file()
    assert foreign_file.read_text(encoding="utf-8") == foreign_content


def test_is_autostart_enabled_is_false_for_foreign_file(tmp_path: Path):
    foreign_file = tmp_path / "geezkey.desktop"
    foreign_file.write_text(
        "[Desktop Entry]\nType=Application\nName=OtherApp\n",
        encoding="utf-8",
    )
    assert is_autostart_enabled(target_path=foreign_file) is False


def test_enable_and_disable_return_false_when_dir_not_writable(tmp_path: Path):
    readonly_dir = tmp_path / "readonly_autostart"
    readonly_dir.mkdir()
    target = readonly_dir / "geezkey.desktop"

    # Test enable failure when dir is not writable
    readonly_dir.chmod(0o555)
    try:
        ok_enable, msg_enable = enable_autostart(target_path=target)
        assert ok_enable is False
        assert "Failed to enable autostart" in msg_enable
    finally:
        readonly_dir.chmod(0o755)

    # Create managed file while writable
    ok_init, _ = enable_autostart(target_path=target)
    assert ok_init is True
    assert target.is_file()

    # Test disable failure when dir is not writable (cannot unlink file)
    readonly_dir.chmod(0o555)
    try:
        ok_disable, msg_disable = disable_autostart(target_path=target)
        assert ok_disable is False
        assert "Failed to disable autostart" in msg_disable
        assert target.is_file()
    finally:
        readonly_dir.chmod(0o755)

    # Confirm clean deletion once permissions restored
    ok_clean, _ = disable_autostart(target_path=target)
    assert ok_clean is True
    assert not target.exists()


def test_enable_autostart_quotes_paths_with_spaces_and_ends_with_minimized(tmp_path: Path):
    target = tmp_path / "geezkey.desktop"
    python_with_spaces = "/home/user/my programs/venv/bin/python"

    assert quote_exec_path("/bin/python") == "/bin/python"
    assert quote_exec_path(python_with_spaces) == f'"{python_with_spaces}"'

    ok, _ = enable_autostart(target_path=target, python_exec=python_with_spaces)
    assert ok is True

    content = target.read_text(encoding="utf-8")
    expected_exec = f'Exec="{python_with_spaces}" -m geezkey.main --minimized'
    assert expected_exec in content
    for line in content.splitlines():
        if line.startswith("Exec="):
            assert line.endswith(" --minimized")


def test_enable_autostart_creates_missing_directories(tmp_path: Path):
    nested_target = tmp_path / "nested" / "deep" / "autostart" / "geezkey.desktop"
    assert not nested_target.parent.exists()

    success, _ = enable_autostart(target_path=nested_target)
    assert success is True
    assert nested_target.is_file()


def test_enable_autostart_never_raises_on_failure(tmp_path: Path):
    invalid_target = tmp_path / "unwriteable_dir"
    invalid_target.mkdir()
    success, err = enable_autostart(target_path=invalid_target)
    assert success is False
    assert "Failed to enable autostart" in err


def test_disable_autostart_never_raises_on_failure():
    with patch("geezkey.services.autostart_service.Path.exists", side_effect=OSError("disk error")):
        success, err = disable_autostart(target_path=Path("/some/path"))
        assert success is False
        assert "Failed to disable autostart" in err


def test_get_python_executable_prefers_custom_or_venv():
    custom = "/custom/python"
    assert get_python_executable(custom) == custom

    default_exec = get_python_executable()
    assert isinstance(default_exec, str)
    assert len(default_exec) > 0


def test_enable_autostart_uses_geezkey_when_on_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("shutil.which", lambda cmd: "/usr/bin/geezkey" if cmd == "geezkey" else None)
    target = tmp_path / "geezkey.desktop"

    ok, msg = enable_autostart(target_path=target)
    assert ok is True
    content = target.read_text(encoding="utf-8")
    assert "Exec=/usr/bin/geezkey --minimized\n" in content
    assert MARKER_LINE in content


def test_enable_autostart_quotes_geezkey_path_with_spaces(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    custom_bin = "/opt/my apps/bin/geezkey"
    monkeypatch.setattr("shutil.which", lambda cmd: custom_bin if cmd == "geezkey" else None)
    target = tmp_path / "geezkey.desktop"

    ok, msg = enable_autostart(target_path=target)
    assert ok is True
    content = target.read_text(encoding="utf-8")
    assert f'Exec="{custom_bin}" --minimized\n' in content
    assert MARKER_LINE in content


def test_enable_autostart_falls_back_to_venv_when_geezkey_not_on_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("shutil.which", lambda _: None)
    target = tmp_path / "geezkey.desktop"

    ok, msg = enable_autostart(target_path=target)
    assert ok is True
    content = target.read_text(encoding="utf-8")
    assert "-m geezkey.main --minimized\n" in content
    assert MARKER_LINE in content

