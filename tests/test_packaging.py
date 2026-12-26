"""Unit tests for packaging entry points, data files, and templates."""

import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from geezkey.core.config_manager import BUNDLED_DEFAULT_PATH, ConfigManager
from geezkey.core.validation import validate_layout
from geezkey.ibus.engine import run as engine_run
from geezkey.main import main as app_main

REPO_ROOT = Path(__file__).resolve().parents[1]


def test_bundled_default_layout_exists_and_valid():
    """Verify bundled default_layout_v2.json exists and satisfies layout schema."""
    from geezkey.core.layout_v2 import validate_layout_v2

    assert BUNDLED_DEFAULT_PATH.is_file()

    with open(BUNDLED_DEFAULT_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)

    assert data.get("schema_version") == 2
    assert data.get("name") is not None
    assert "layers" in data
    assert "base" in data["layers"]

    val_res = validate_layout_v2(data)
    assert val_res.ok is True


def test_app_loads_default_layout_via_config_manager(tmp_path: Path):
    """Test loading the default layout through ConfigManager code path."""
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    layout_data, val_res = cm.load_layout("default")
    assert val_res.ok is True
    assert layout_data["schema_version"] == 2
    assert "base" in layout_data["layers"]


def test_packaging_desktop_file_valid():
    """Verify packaging/<application-id>.desktop exists and contains correct metadata."""
    from geezkey.main import APP_ID

    desktop_file = REPO_ROOT / "packaging" / f"{APP_ID}.desktop"
    assert desktop_file.is_file()

    # Ensure old launcher is removed
    old_desktop_file = REPO_ROOT / "packaging" / "geezkey.desktop"
    assert not old_desktop_file.exists(), f"Old {old_desktop_file} must be removed"

    content = desktop_file.read_text(encoding="utf-8")
    assert "[Desktop Entry]" in content
    assert "Name=GeezKey" in content
    assert "Exec=geezkey" in content
    assert f"Icon={APP_ID}" in content
    assert f"StartupWMClass={APP_ID}" in content
    assert "Categories=Utility;" in content
    assert "Terminal=false" in content

    # Verify icon exists in package
    icon_pkg_file = REPO_ROOT / "packaging" / "icons" / "hicolor" / "128x128" / "apps" / f"{APP_ID}.png"
    assert icon_pkg_file.is_file()

    validator = shutil.which("desktop-file-validate")
    if validator:
        res = subprocess.run([validator, str(desktop_file)], capture_output=True, text=True)
        assert res.returncode == 0


def test_packaging_ibus_component_template():
    """Verify packaging/ibus/geezkey.xml.in uses @BINDIR@ template and header comment."""
    component_template = REPO_ROOT / "packaging" / "ibus" / "geezkey.xml.in"
    assert component_template.is_file()

    content = component_template.read_text(encoding="utf-8")
    assert "<exec>@BINDIR@/geezkey-engine</exec>" in content
    assert "<name>org.freedesktop.IBus.GeezKey</name>" in content
    assert "<version>1.2.0~rc4</version>" in content
    assert "Packaging Template" in content
    assert "src/geezkey/ibus/component.xml" in content


def test_entry_point_functions_callable():
    """Ensure both console script entry points are importable and callable."""
    assert callable(app_main)
    assert callable(engine_run)


def test_console_entry_point_uses_dependency_light_launcher():
    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'geezkey = "geezkey.launcher:main"' in pyproject


def test_rendered_ibus_component_xml():
    """Verify rendered packaging/ibus/geezkey.xml is valid XML with /usr/bin/geezkey-engine."""
    import xml.etree.ElementTree as ET

    component_xml = REPO_ROOT / "packaging" / "ibus" / "geezkey.xml"
    assert component_xml.is_file()

    tree = ET.parse(component_xml)
    root = tree.getroot()
    assert root.tag == "component"

    exec_elem = root.find("exec")
    assert exec_elem is not None
    assert exec_elem.text == "/usr/bin/geezkey-engine"

    ver_elem = root.find("version")
    assert ver_elem is not None
    assert ver_elem.text == "1.2.0~rc4"

    engines = root.findall(".//engine/name")
    engine_names = [e.text for e in engines]
    assert "geezkey" in engine_names


def test_debian_packaging_files_exist():
    """Verify all required Debian packaging files and build script exist."""
    deb_dir = REPO_ROOT / "packaging" / "debian"
    assert (deb_dir / "control").is_file()
    assert (deb_dir / "rules").is_file()
    assert (deb_dir / "changelog").is_file()
    assert (deb_dir / "copyright").is_file()
    assert (deb_dir / "source" / "format").is_file()
    assert (deb_dir / "geezkey.install").is_file()

    build_script = REPO_ROOT / "scripts" / "build_deb.sh"
    assert build_script.is_file()
    assert os.access(build_script, os.X_OK)


def test_fedora_packaging_files_exist_and_use_portable_component_path():
    """Verify the Fedora package installs the engine and IBus component."""
    spec = REPO_ROOT / "packaging" / "fedora" / "geezkey.spec"
    assert spec.is_file()
    content = spec.read_text(encoding="utf-8")

    assert "Name:           geezkey" in content
    assert "%pyproject_wheel" in content
    assert "%pyproject_install" in content
    assert "python3-gobject" in content
    assert "gtk4" in content
    assert "libadwaita" in content
    assert "ibus" in content
    assert "%{_datadir}/ibus/component/geezkey.xml" in content
    assert "%{_datadir}/applications/org.geezkey.GeezKey.desktop" in content


def test_arch_packaging_files_exist_and_use_portable_component_path():
    """Verify the Arch package declares runtime dependencies and installs IBus data."""
    pkgbuild = REPO_ROOT / "packaging" / "arch" / "PKGBUILD"
    assert pkgbuild.is_file()
    content = pkgbuild.read_text(encoding="utf-8")

    assert "pkgname=geezkey" in content
    assert "python-gobject" in content
    assert "gtk4" in content
    assert "libadwaita" in content
    assert "ibus" in content
    assert "/usr/share/ibus/component/geezkey.xml" in content
    assert "/usr/share/applications/org.geezkey.GeezKey.desktop" in content


@pytest.mark.parametrize("args", [[], ["--tag", "v1.2.0-rc4"]])
def test_packaging_validation_command_passes(args):
    """Run the repository-level packaging validation command."""
    checker = REPO_ROOT / "scripts" / "check_packaging.py"
    assert checker.is_file()
    result = subprocess.run(
        ["python3", str(checker), *args],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "Packaging validation passed" in result.stdout


def test_packaging_rejects_mismatched_release_tag():
    result = subprocess.run(
        ["python3", "scripts/check_packaging.py", "--tag", "v0.0.0"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert "Expected release tag" in result.stderr


def test_packaging_icons_exist():
    """Verify all standard FreeDesktop hicolor icons and pixmap exist."""
    icons_dir = REPO_ROOT / "packaging" / "icons"
    assert (icons_dir / "geezkey.png").is_file()

    expected_sizes = [16, 24, 32, 48, 64, 128, 256, 512]
    for size in expected_sizes:
        dim = f"{size}x{size}"
        hicolor_app = icons_dir / "hicolor" / dim / "apps" / "geezkey.png"
        assert hicolor_app.is_file(), f"Missing icon {hicolor_app}"
        assert hicolor_app.stat().st_size > 0

        # Also check org.geezkey.GeezKey.png
        app_id_icon = icons_dir / "hicolor" / dim / "apps" / "org.geezkey.GeezKey.png"
        assert app_id_icon.is_file(), f"Missing app-id icon {app_id_icon}"

    # Verify debian install rules include icons
    install_file = REPO_ROOT / "packaging" / "debian" / "geezkey.install"
    install_text = install_file.read_text(encoding="utf-8")
    assert "packaging/icons/hicolor/* usr/share/icons/hicolor/" in install_text
    assert "packaging/icons/geezkey.png usr/share/pixmaps/" in install_text


def test_bundled_icons_exist():
    """Verify bundled icons for wheel and uninstalled execution exist."""
    bundled_dir = REPO_ROOT / "src" / "geezkey" / "data" / "icons"
    assert (bundled_dir / "geezkey.png").is_file()
    assert (bundled_dir / "geezkey_128.png").is_file()

    for size in [16, 24, 32, 48, 64, 128, 256, 512]:
        dim = f"{size}x{size}"
        assert (bundled_dir / "hicolor" / dim / "apps" / "geezkey.png").is_file()
        assert (bundled_dir / "hicolor" / dim / "apps" / "org.geezkey.GeezKey.png").is_file()


def test_stylesheet_and_fonts_packaging():
    """Verify src/geezkey/app/style.css variables, classes, and font recommendations."""
    style_path = REPO_ROOT / "src" / "geezkey" / "app" / "style.css"
    assert style_path.is_file()
    content = style_path.read_text(encoding="utf-8")

    assert "#4F46E5" in content
    assert "surface" in content
    assert "card_background" in content
    assert "card_border" in content
    assert "app_text" in content
    assert "muted_text" in content
    assert "accent_color" in content
    assert ".ethiopic" in content
    assert "Noto Sans Ethiopic" in content
    assert "Abyssinica SIL" in content

    # pyproject.toml package data includes style.css
    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert '"geezkey.app" = ["style.css"]' in pyproject

    # debian/control recommends fonts-noto-core
    control = (REPO_ROOT / "packaging" / "debian" / "control").read_text(encoding="utf-8")
    assert "fonts-noto-core" in control



