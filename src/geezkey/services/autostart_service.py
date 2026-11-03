"""Autostart service for managing user-level XDG autostart desktop entry."""

from __future__ import annotations

import os
from pathlib import Path
import sys

AUTOSTART_DIR = Path.home() / ".config" / "autostart"
AUTOSTART_PATH = AUTOSTART_DIR / "geezkey.desktop"


def get_python_executable(custom_python: str | Path | None = None) -> str:
    """Return the absolute path to the virtualenv or running Python executable."""
    if custom_python is not None:
        return str(custom_python)

    # 1. Prefer .venv/bin/python in repository root if it exists
    repo_root = Path(__file__).resolve().parents[3]
    venv_py = repo_root / ".venv" / "bin" / "python"
    if venv_py.is_file():
        return str(venv_py)

    # 2. Fall back to sys.executable or "python3"
    return sys.executable or "python3"


def enable_autostart(
    target_path: Path | None = None,
    python_exec: str | Path | None = None,
) -> tuple[bool, str]:
    """Write standard XDG autostart desktop entry for GeezKey.

    Creates target directory if missing. Never raises; returns (success, message).
    """
    dest = target_path if target_path is not None else AUTOSTART_PATH
    py_path = get_python_executable(python_exec)

    desktop_content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=GeezKey\n"
        f"Exec={py_path} -m geezkey.main\n"
        "Hidden=false\n"
        "X-GNOME-Autostart-enabled=true\n"
        "Terminal=false\n"
        "Comment=GeezKey Amharic Input Method\n"
    )

    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(desktop_content, encoding="utf-8")
        return True, f"Autostart enabled at {dest}"
    except Exception as exc:
        return False, f"Failed to enable autostart: {exc}"


def disable_autostart(target_path: Path | None = None) -> tuple[bool, str]:
    """Remove the XDG autostart desktop entry if present.

    Never raises; returns (success, message). No error if already absent.
    """
    dest = target_path if target_path is not None else AUTOSTART_PATH

    try:
        if dest.is_file():
            dest.unlink()
            return True, f"Autostart disabled; removed {dest}"
        return True, "Autostart already disabled (file not present)"
    except Exception as exc:
        return False, f"Failed to disable autostart: {exc}"


def is_autostart_enabled(target_path: Path | None = None) -> bool:
    """Check if the XDG autostart desktop entry exists."""
    dest = target_path if target_path is not None else AUTOSTART_PATH
    try:
        return dest.is_file()
    except Exception:
        return False
