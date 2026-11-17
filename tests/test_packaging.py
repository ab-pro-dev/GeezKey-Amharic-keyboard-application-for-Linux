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
    """Verify packaging/geezkey.desktop exists and contains correct metadata."""
    desktop_file = REPO_ROOT / "packaging" / "geezkey.desktop"
    assert desktop_file.is_file()

    content = desktop_file.read_text(encoding="utf-8")
    assert "[Desktop Entry]" in content
    assert "Name=GeezKey" in content
    assert "Exec=geezkey" in content
    assert "Icon=geezkey" in content
    assert "Categories=Utility;" in content
    assert "Terminal=false" in content

    validator = shutil.which("desktop-file-validate")
    if validator:
        res = subprocess.run([validator, str(desktop_file)], capture_output=True, text=True)
        assert res.returncode == 0


def test_packaging_ibus_component_template():
    """Verify packaging/ibus/geezkey.xml.in has installed command path and header comment."""
    component_template = REPO_ROOT / "packaging" / "ibus" / "geezkey.xml.in"
    assert component_template.is_file()

    content = component_template.read_text(encoding="utf-8")
    assert "<exec>/usr/bin/geezkey-engine</exec>" in content
    assert "<name>org.freedesktop.IBus.GeezKey</name>" in content
    assert "<version>1.1.0rc1</version>" in content
    assert "Packaging Template" in content
    assert "src/geezkey/ibus/component.xml" in content


def test_entry_point_functions_callable():
    """Ensure both console script entry points are importable and callable."""
    assert callable(app_main)
    assert callable(engine_run)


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
    assert ver_elem.text == "1.1.0rc1"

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

