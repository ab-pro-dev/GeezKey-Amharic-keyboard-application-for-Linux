"""Lightweight installation diagnostics for cross-distribution support."""

from __future__ import annotations

from dataclasses import dataclass
import importlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from typing import Callable, Mapping, Sequence

from geezkey.services.input_source_service import find_component_xml, lists_geezkey


@dataclass(frozen=True)
class DiagnosticCheck:
    name: str
    status: str
    detail: str


def read_os_release(path: Path = Path("/etc/os-release")) -> dict[str, str]:
    """Read the standard os-release file without evaluating shell syntax."""
    result: dict[str, str] = {}
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            result[key] = value.strip().strip('"').strip("'")
    except OSError:
        pass
    return result


def detect_display_server(env: Mapping[str, str] | None = None) -> str:
    values = env if env is not None else os.environ
    if values.get("WAYLAND_DISPLAY"):
        return "Wayland"
    if values.get("DISPLAY"):
        return "X11"
    session_type = values.get("XDG_SESSION_TYPE", "").lower()
    if session_type in {"wayland", "x11"}:
        return session_type.capitalize()
    return "Unknown"


def detect_desktop(env: Mapping[str, str] | None = None) -> str:
    values = env if env is not None else os.environ
    desktop = values.get("XDG_CURRENT_DESKTOP") or values.get("DESKTOP_SESSION")
    return desktop or "Unknown"


def distro_package_hint(distro_id: str) -> str:
    """Return the most useful dependency command for common distro families."""
    normalized = distro_id.lower()
    if normalized in {"fedora", "rhel", "centos", "rocky", "almalinux"}:
        return "sudo dnf install python3-gobject python3-ibus gtk4 libadwaita ibus ibus-gtk4"
    if normalized in {"arch", "manjaro", "cachyos", "endeavouros"}:
        return "sudo pacman -S python-gobject gtk4 libadwaita ibus"
    if normalized in {"debian", "ubuntu", "linuxmint", "kali", "pop"}:
        return "sudo apt install python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-ibus-1.0 ibus"
    return "Install Python GObject, GTK 4, Libadwaita, and IBus using your distribution's package manager."


def _probe_gi(namespace: str, version: str, minimum: tuple[int, int]) -> tuple[bool, str]:
    try:
        import gi

        gi.require_version(namespace, version)
        module = importlib.import_module(f"gi.repository.{namespace}")
        parts = []
        for part in ("major", "minor", "micro"):
            getter = getattr(module, f"get_{part}_version", None)
            parts.append(getter() if getter else getattr(module, f"{part.upper()}_VERSION"))
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"
    installed = ".".join(map(str, parts))
    if tuple(parts[:2]) < minimum:
        return False, f"{installed} (requires {minimum[0]}.{minimum[1]} or newer)"
    return True, installed


def _run_ibus_list_engine() -> tuple[bool, str]:
    ibus = shutil.which("ibus")
    if ibus is None:
        return False, "ibus command not found"
    try:
        result = subprocess.run(
            [ibus, "list-engine"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, f"could not query IBus: {exc}"
    if result.returncode != 0:
        detail = result.stderr.strip() or f"exit status {result.returncode}"
        return False, detail
    if lists_geezkey(result.stdout):
        return True, "GeezKey is registered with IBus"
    return False, "GeezKey is not listed by IBus"


def collect_diagnostics(
    *,
    env: Mapping[str, str] | None = None,
    os_release: Mapping[str, str] | None = None,
    which: Callable[[str], str | None] = shutil.which,
    ibus_probe: Callable[[], tuple[bool, str]] = _run_ibus_list_engine,
) -> tuple[dict[str, str], list[DiagnosticCheck]]:
    release = dict(os_release or read_os_release())
    distro = release.get("PRETTY_NAME") or release.get("ID") or "Unknown"
    distro_id = release.get("ID", "")

    checks = [
        DiagnosticCheck("Python", "OK" if sys.version_info >= (3, 11) else "TOO OLD", platform.python_version()),
        DiagnosticCheck("Distribution", "INFO", distro),
        DiagnosticCheck("Desktop", "INFO", detect_desktop(env)),
        DiagnosticCheck("Display server", "INFO", detect_display_server(env)),
    ]

    for name, namespace, version, minimum in (
        ("GTK 4", "Gtk", "4.0", (4, 6)),
        ("Libadwaita", "Adw", "1", (1, 4)),
        ("IBus bindings", "IBus", "1.0", (1, 5)),
    ):
        ok, detail = _probe_gi(namespace, version, minimum)
        checks.append(DiagnosticCheck(name, "OK" if ok else "MISSING", detail))

    engine_path = which("geezkey-engine")
    checks.append(
        DiagnosticCheck(
            "GeezKey engine command",
            "OK" if engine_path else "MISSING",
            engine_path or "geezkey-engine is not on PATH",
        )
    )

    component = find_component_xml(env=env)
    checks.append(
        DiagnosticCheck(
            "IBus component",
            "OK" if component else "MISSING",
            str(component) if component else "geezkey.xml was not found",
        )
    )

    ibus_ok, ibus_detail = ibus_probe()
    checks.append(DiagnosticCheck("IBus registration", "OK" if ibus_ok else "WARN", ibus_detail))

    metadata = {"distro_id": distro_id, "package_hint": distro_package_hint(distro_id)}
    return metadata, checks


def run_diagnostics(argv: Sequence[str] | None = None) -> int:
    """Print diagnostics and return zero; missing items are reported, not hidden."""
    del argv
    metadata, checks = collect_diagnostics()
    print("GeezKey diagnostics")
    print("==================")
    for check in checks:
        print(f"{check.status:7} {check.name}: {check.detail}")
    print()
    print(f"Suggested dependency command: {metadata['package_hint']}")
    print("Note: IBus must be enabled in the current desktop session.")
    return 0
