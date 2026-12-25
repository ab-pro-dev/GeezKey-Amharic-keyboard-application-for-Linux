"""Exercise real widget test collection in a process without a display."""

import os
from pathlib import Path
import subprocess
import sys


def test_headless_widget_skipped_and_logic_runs():
    env = dict(os.environ, GDK_BACKEND="x11", PYTEST_ADDOPTS="")
    env.pop("DISPLAY", None)
    env.pop("WAYLAND_DISPLAY", None)
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--color=no",
         "tests/test_about_page_logic.py::test_get_app_logo_image",
         "tests/test_about_page_logic.py::test_about_constants"],
        cwd=Path(__file__).resolve().parents[1], env=env,
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr[:500]
    assert "1 passed, 1 skipped" in result.stdout
