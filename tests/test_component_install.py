import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest

from geezkey.diagnostics import collect_diagnostics
from geezkey.services.input_source_service import (
    find_component_xml, get_component_search_dirs, lists_geezkey,
)

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/install_ibus_component.py"


@pytest.mark.parametrize("prefix", ["/usr", "/usr/local", "/opt/Geez & Key"])
def test_stage_component(tmp_path, prefix):
    subprocess.run([sys.executable, SCRIPT, "--prefix", prefix, "--destdir", tmp_path], check=True)
    root = tmp_path / prefix.lstrip("/")
    xml = find_component_xml([root / "share"])
    assert shlex.split(ET.parse(xml).findtext("exec")) == [prefix + "/bin/geezkey-engine"]


def test_user_install(tmp_path):
    env = dict(os.environ, HOME=str(tmp_path), XDG_DATA_HOME=str(tmp_path / "data"))
    env.pop("IBUS_COMPONENT_PATH", None)
    engine = tmp_path / ".local/bin/geezkey-engine"
    engine.parent.mkdir(parents=True)
    engine.symlink_to(sys.executable)
    command = [sys.executable, SCRIPT, "--user"]
    subprocess.run(command, env=env, check=True)
    xml = find_component_xml(env=env)
    assert xml == tmp_path / "data/ibus/component/geezkey.xml"
    assert ET.parse(xml).findtext("exec") == str(engine)
    assert subprocess.run(command, env=env).returncode != 0


def test_search_and_diagnostics(tmp_path):
    assert get_component_search_dirs(env={"HOME": str(tmp_path)}) == [
        tmp_path / ".local/share/ibus/component",
        Path("/usr/local/share/ibus/component"), Path("/usr/share/ibus/component"),
    ]
    xml = tmp_path / "geezkey.xml"
    xml.touch()
    env = {"IBUS_COMPONENT_PATH": f":/missing:{tmp_path}"}
    assert get_component_search_dirs(env=env) == [Path("/missing"), tmp_path]
    assert find_component_xml(env=env) == xml
    _, checks = collect_diagnostics(env=env, ibus_probe=lambda: (False, "offline"))
    assert any(c.name == "IBus component" and c.detail == str(xml) for c in checks)
    assert not lists_geezkey("  geezkeyspike - GeezKey Spike")
    assert lists_geezkey("  geezkey - GeezKey (Amharic)")


@pytest.mark.skipif(not shutil.which("ibus"), reason="IBus tools unavailable")
def test_ibus_reads_custom_component(tmp_path):
    directory = tmp_path / "custom"
    subprocess.run([sys.executable, SCRIPT, "--prefix", "/usr/local",
                    "--component-dir", "/custom", "--destdir", tmp_path], check=True)
    env = dict(os.environ, IBUS_COMPONENT_PATH=str(directory))
    cache = f"--file={tmp_path / 'cache'}"
    subprocess.run(["ibus", "write-cache", cache], env=env, check=True)
    registry = subprocess.check_output(["ibus", "read-cache", cache], env=env)
    component = ET.fromstring(registry).find("./components/component")
    assert component.findtext("exec") == "/usr/local/bin/geezkey-engine"
    assert component.findtext("engines/engine/name") == "geezkey"
