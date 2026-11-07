"""Autostart service for managing user-level XDG autostart desktop entry."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import sys

AUTOSTART_DIR = Path.home() / ".config" / "autostart"
AUTOSTART_PATH = AUTOSTART_DIR / "geezkey.desktop"
MARKER_LINE = "X-GeezKey-Managed=true"


def quote_exec_path(path: str) -> str:
    """Quote an executable path for XDG desktop Exec key if it contains spaces."""
    if " " in path or "\t" in path:
        escaped = (
            path.replace("\\", "\\\\")
            .replace('"', '\\"')
            .replace("$", "\\$")
            .replace("`", "\\`")
        )
        return f'"{escaped}"'
    return path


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


def get_autostart_exec_command(
    custom_python: str | Path | None = None,
    which_cmd: str = "geezkey",
) -> str:
    """Determine the Exec command line for the autostart desktop entry.

    When the installed command 'geezkey' is found on PATH via shutil.which(),
    uses that command path (quoted if needed) + " --minimized".
    Otherwise, falls back to "<python_executable> -m geezkey.main --minimized".
    """
    if custom_python is None:
        cmd_path = shutil.which(which_cmd)
        if cmd_path:
            quoted_cmd = quote_exec_path(cmd_path)
            return f"{quoted_cmd} --minimized"

    raw_py = get_python_executable(custom_python)
    quoted_py = quote_exec_path(raw_py)
    return f"{quoted_py} -m geezkey.main --minimized"


def enable_autostart(
    target_path: Path | None = None,
    python_exec: str | Path | None = None,
) -> tuple[bool, str]:
    """Write standard XDG autostart desktop entry for GeezKey.

    Creates target directory if missing. Never raises; returns (success, message).
    """
    dest = target_path if target_path is not None else AUTOSTART_PATH
    exec_line = get_autostart_exec_command(custom_python=python_exec)

    desktop_content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=GeezKey\n"
        "Comment=Customizable Amharic keyboard\n"
        f"Exec={exec_line}\n"
        "Terminal=false\n"
        "Hidden=false\n"
        "X-GNOME-Autostart-enabled=true\n"
        f"{MARKER_LINE}\n"
    )

    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(desktop_content, encoding="utf-8")
        return True, f"Autostart enabled at {dest}"
    except Exception as exc:
        return False, f"Failed to enable autostart: {exc}"


def is_autostart_enabled(target_path: Path | None = None) -> bool:
    """Check if the XDG autostart desktop entry exists and is managed by GeezKey."""
    dest = target_path if target_path is not None else AUTOSTART_PATH
    try:
        if not dest.is_file():
            return False
        content = dest.read_text(encoding="utf-8", errors="replace")
        return MARKER_LINE in content
    except Exception:
        return False


def disable_autostart(target_path: Path | None = None) -> tuple[bool, str]:
    """Remove the XDG autostart desktop entry if present and managed by GeezKey.

    Leaves foreign files without the marker untouched.
    Never raises; returns (success, message).
    """
    dest = target_path if target_path is not None else AUTOSTART_PATH

    try:
        if not dest.exists():
            return True, "Autostart already disabled (file not present)"

        if not dest.is_file():
            return False, f"Target path {dest} is not a regular file"

        content = dest.read_text(encoding="utf-8", errors="replace")
        if MARKER_LINE not in content:
            return False, f"File at {dest} is not managed by GeezKey; leaving untouched"

        dest.unlink()
        return True, f"Autostart disabled; removed {dest}"
    except Exception as exc:
        return False, f"Failed to disable autostart: {exc}"
