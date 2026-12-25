"""Tests for D1a cross-distro fixes."""

from __future__ import annotations

import json
from pathlib import Path
import pytest
import subprocess
import sys

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk

from geezkey.core.config_manager import ConfigManager

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_missing_adw_exits_with_friendly_message():
    """When Adw cannot be imported, main() prints 'Please install libadwaita' and exits 1."""
    code = (
        "import builtins, sys\n"
        "real_import = builtins.__import__\n"
        "def fake_import(name, globals=None, locals=None, fromlist=(), level=0):\n"
        "    if name == 'gi.repository' and fromlist and 'Adw' in fromlist:\n"
        "        raise ImportError('No module named Adw')\n"
        "    return real_import(name, globals, locals, fromlist, level)\n"
        "builtins.__import__ = fake_import\n"
        "from geezkey.main import main\n"
        "sys.exit(main([]))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1
    assert "Please install libadwaita" in (proc.stderr + proc.stdout)


@pytest.mark.gtk
def test_home_page_delete_without_adw_has_no_name_error(tmp_path: Path, monkeypatch):
    """HomePage delete confirmation and toast work cleanly without NameError if Adw is absent."""
    from types import SimpleNamespace
    from geezkey.app import home_page as hp

    cm = ConfigManager(tmp_path / "cfg")
    cm.ensure_initialized()
    with open(cm.layouts_dir / "default.json", "r", encoding="utf-8") as f:
        extra = json.load(f)
    extra["name"] = "Extra"
    cm.save_layout("extra", extra)

    page = hp.HomePage(cm)

    monkeypatch.setattr(hp, "HAS_ADW", False)
    monkeypatch.delattr(hp, "Adw", raising=False)
    monkeypatch.setattr(Gtk.AlertDialog, "choose", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(hp, "delete_layout", lambda _cm, _name: SimpleNamespace(ok=True, message="Deleted"))

    class FakeWin:
        def add_toast(self, _toast):
            raise AssertionError("Adw.Toast must not be called when HAS_ADW is False")

    monkeypatch.setattr(page, "get_root", lambda: FakeWin())
    monkeypatch.setattr(page, "refresh_layouts_list", lambda: None)

    page._on_delete_layout_clicked("extra")
    page._perform_delete_layout("extra")


def test_main_requires_gdk_4():
    """main.py must pin gi.require_version('Gdk', '4.0')."""
    src = (REPO_ROOT / "src" / "geezkey" / "main.py").read_text(encoding="utf-8")
    assert 'gi.require_version("Gdk", "4.0")' in src


def test_dev_component_xml_has_no_personal_home_path():
    """src/geezkey/ibus/component.xml must use @REPO_ROOT@ placeholder without /home/ paths."""
    xml_text = (REPO_ROOT / "src" / "geezkey" / "ibus" / "component.xml").read_text(
        encoding="utf-8"
    )
    assert "/home/" not in xml_text
    assert "@REPO_ROOT@" in xml_text


def test_debian_control_and_pyproject_pins():
    """packaging/debian/control and pyproject.toml must declare D1a minimum versions."""
    control = (REPO_ROOT / "packaging" / "debian" / "control").read_text(encoding="utf-8")
    for dep in (
        "python3 (>= 3.11)",
        "gir1.2-gtk-4.0 (>= 4.6)",
        "gir1.2-adw-1 (>= 1.4)",
        "gir1.2-ibus-1.0 (>= 1.5)",
    ):
        assert dep in control

    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'requires-python = ">=3.11"' in pyproject
    assert 'version = "1.2.0rc3"' in pyproject


@pytest.mark.gtk
def test_preferences_hides_osk_switch_and_preserves_config(tmp_path: Path):
    """On-Screen Keyboard switch is hidden in Preferences UI while enable_osk stays in config."""
    from geezkey.app.preferences_page import PreferencesPage, load_preferences, save_preference

    cm = ConfigManager(tmp_path / "cfg")
    cm.ensure_initialized()
    save_preference(cm, "enable_osk", True)

    page = PreferencesPage(cm)
    if hasattr(page, "osk_row"):
        assert page.osk_row.get_visible() is False
    else:
        assert page.osk_switch.get_parent().get_visible() is False

    # Config setting remains intact
    reloaded = load_preferences(cm)
    assert reloaded["enable_osk"] is True


def test_release_notes_d1a_compatibility_and_filename():
    """docs/release-notes-1.2.0-rc1.md uses GitHub filename and updated compatibility text."""
    notes = (REPO_ROOT / "docs" / "release-notes-1.2.0-rc1.md").read_text(encoding="utf-8")
    assert "./geezkey_1.2.0.rc1-1_all.deb" in notes
    assert "Ubuntu (GNOME, Wayland)" in notes
    assert "X11 sessions" in notes
    assert "Ubuntu 22.04, Debian 12 and Linux Mint 21" in notes
