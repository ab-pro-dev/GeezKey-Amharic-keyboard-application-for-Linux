"""Tests for dependency-light cross-distribution diagnostics."""

from pathlib import Path

from geezkey.diagnostics import (
    _probe_gi,
    collect_diagnostics,
    detect_desktop,
    detect_display_server,
    distro_package_hint,
    read_os_release,
)


def test_probe_checks_installed_version(monkeypatch):
    from types import SimpleNamespace
    import sys
    monkeypatch.setitem(sys.modules, "gi", SimpleNamespace(require_version=lambda *_: None))
    module = SimpleNamespace(MAJOR_VERSION=1, MINOR_VERSION=3, MICRO_VERSION=2)
    monkeypatch.setitem(sys.modules, "gi.repository.Adw", module)
    ok, detail = _probe_gi("Adw", "1", (1, 4))
    assert not ok and "1.3.2" in detail and "1.4" in detail
    module.MINOR_VERSION = 9
    assert _probe_gi("Adw", "1", (1, 4)) == (True, "1.9.2")


def test_read_os_release_is_safe_and_parses_values(tmp_path: Path):
    path = tmp_path / "os-release"
    path.write_text('ID=fedora\nPRETTY_NAME="Fedora Linux"\n# comment\n', encoding="utf-8")
    assert read_os_release(path) == {"ID": "fedora", "PRETTY_NAME": "Fedora Linux"}


def test_display_and_desktop_detection():
    env = {"WAYLAND_DISPLAY": "wayland-0", "XDG_CURRENT_DESKTOP": "KDE"}
    assert detect_display_server(env) == "Wayland"
    assert detect_desktop(env) == "KDE"
    assert detect_display_server({"DISPLAY": ":0"}) == "X11"
    assert detect_display_server({}) == "Unknown"


def test_package_hints_cover_common_distributions():
    assert "dnf" in distro_package_hint("fedora")
    assert "pacman" in distro_package_hint("arch")
    assert "apt" in distro_package_hint("ubuntu")
    assert "package manager" in distro_package_hint("unknown")


def test_collect_diagnostics_is_testable_without_running_ibus():
    metadata, checks = collect_diagnostics(
        env={"DISPLAY": ":0", "XDG_CURRENT_DESKTOP": "XFCE"},
        os_release={"ID": "kali", "PRETTY_NAME": "Kali GNU/Linux"},
        which=lambda command: "/usr/bin/ibus" if command == "ibus" else None,
        ibus_probe=lambda: (False, "IBus daemon is not running"),
    )
    assert metadata["distro_id"] == "kali"
    assert any(check.name == "Desktop" and check.detail == "XFCE" for check in checks)
    assert any(check.name == "Display server" and check.detail == "X11" for check in checks)
    assert any(check.name == "IBus registration" and check.status == "WARN" for check in checks)
