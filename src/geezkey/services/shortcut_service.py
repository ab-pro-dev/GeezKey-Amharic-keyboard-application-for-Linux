"""Shortcut service for reading, detecting conflicts, backing up, and restoring desktop shortcuts."""

from __future__ import annotations

import subprocess
from typing import Any, Callable

# Whitelist of specific gsettings keys this feature is allowed to manage
ALLOWED_SHORTCUT_KEYS: frozenset[tuple[str, str]] = frozenset({
    ("org.gnome.desktop.wm.keybindings", "switch-input-source"),
    ("org.gnome.desktop.wm.keybindings", "switch-input-source-backward"),
    ("org.freedesktop.ibus.general.hotkey", "trigger"),
    ("org.freedesktop.ibus.general.hotkey", "triggers"),
})


def _run_gsettings_cmd(args: list[str]) -> tuple[int, str, str]:
    """Low-level execution seam for gsettings commands.

    Isolated so tests can easily monkeypatch without executing real commands.
    Returns (returncode, stdout, stderr).
    """
    try:
        res = subprocess.run(
            ["gsettings", *args],
            capture_output=True,
            text=True,
            timeout=3,
        )
        return res.returncode, res.stdout.strip(), res.stderr.strip()
    except Exception as exc:
        return 1, "", str(exc)


# Callable reference allowing test injection
_gsettings_runner: Callable[[list[str]], tuple[int, str, str]] = _run_gsettings_cmd


def parse_gsettings_list(val_str: str) -> list[str]:
    """Safely parse gsettings list output into a list of strings."""
    cleaned = val_str.strip()
    if not cleaned or cleaned in ("@as []", "[]"):
        return []

    if cleaned.startswith("@as [") and cleaned.endswith("]"):
        cleaned = cleaned[4:]

    if cleaned.startswith("[") and cleaned.endswith("]"):
        content = cleaned[1:-1].strip()
        if not content:
            return []

        items: list[str] = []
        for part in content.split(","):
            part = part.strip()
            if (part.startswith("'") and part.endswith("'")) or (
                part.startswith('"') and part.endswith('"')
            ):
                items.append(part[1:-1])
            elif part:
                items.append(part)
        return items

    return [cleaned]


def normalize_binding(binding: str) -> str:
    """Normalize keyboard shortcuts into a canonical token string for comparison.

    Maps modifiers and syntax variants into a standard form, e.g.:
    '<Control>space', 'Control+space', and 'ctrl+space' -> 'ctrl+space'.
    """
    b = binding.lower().strip().replace("<", "").replace(">", "+")
    parts = [p.strip() for p in b.split("+") if p.strip()]

    normalized: list[str] = []
    for p in parts:
        if p in ("ctrl", "control", "primary"):
            normalized.append("ctrl")
        elif p in ("super", "mod4"):
            normalized.append("super")
        elif p in ("alt", "mod1"):
            normalized.append("alt")
        elif p in ("shift",):
            normalized.append("shift")
        else:
            normalized.append(p)

    mods = sorted([p for p in normalized if p in ("ctrl", "super", "alt", "shift")])
    keys = [p for p in normalized if p not in ("ctrl", "super", "alt", "shift")]
    return "+".join(mods + keys)


def get_current_bindings() -> dict[str, list[str]]:
    """Read the current values of managed shortcut keys via gsettings.

    Never raises; returns empty lists or parsed items.
    Allows lookup via (schema, key), 'schema key', or 'key'.
    """
    results: dict[Any, list[str]] = {}
    managed_keys = [
        ("org.gnome.desktop.wm.keybindings", "switch-input-source"),
        ("org.gnome.desktop.wm.keybindings", "switch-input-source-backward"),
        ("org.freedesktop.ibus.general.hotkey", "trigger"),
    ]

    for schema, key in managed_keys:
        try:
            rc, stdout, _ = _gsettings_runner(["get", schema, key])
            items = parse_gsettings_list(stdout) if rc == 0 else []
        except Exception:
            items = []

        results[(schema, key)] = items
        results[f"{schema} {key}"] = items
        results[key] = items

    return results


def detect_conflict(
    proposed_binding: str, current_bindings: dict[Any, list[str]] | None = None
) -> list[str]:
    """Check if proposed_binding conflicts with any current desktop bindings.

    Returns a list of human-readable conflict descriptions (empty = no conflict).
    """
    if current_bindings is None:
        current_bindings = get_current_bindings()

    proposed_norm = normalize_binding(proposed_binding)
    conflicts: list[str] = []
    inspected_keys: set[tuple[str, str]] = set()

    for k, bindings in current_bindings.items():
        if isinstance(k, tuple) and len(k) == 2:
            schema, key = k
            if (schema, key) in inspected_keys:
                continue
            inspected_keys.add((schema, key))

            for existing in bindings:
                if normalize_binding(existing) == proposed_norm:
                    conflicts.append(
                        f"Conflicts with '{existing}' in {schema} {key}"
                    )

    return conflicts


def backup_current_binding(key_schema: str, key_name: str) -> str:
    """Read and return the raw string value of a managed key for backup storage.

    Never raises; returns empty string on failure.
    """
    if (key_schema, key_name) not in ALLOWED_SHORTCUT_KEYS:
        return ""

    try:
        rc, stdout, _ = _gsettings_runner(["get", key_schema, key_name])
        return stdout if rc == 0 else ""
    except Exception:
        return ""


def set_binding(key_schema: str, key_name: str, value: str) -> tuple[bool, str]:
    """Set a managed shortcut key via gsettings set.

    Validates schema and key against ALLOWED_SHORTCUT_KEYS.
    Never raises; returns (success, error_message).
    """
    if (key_schema, key_name) not in ALLOWED_SHORTCUT_KEYS:
        return (
            False,
            f"Modifying schema '{key_schema}' key '{key_name}' is not allowed",
        )

    try:
        rc, _, stderr = _gsettings_runner(["set", key_schema, key_name, value])
        if rc == 0:
            return True, ""
        return False, stderr or f"Failed to set {key_schema} {key_name}"
    except Exception as exc:
        return False, str(exc)


def restore_binding(
    key_schema: str, key_name: str, backed_up_value: str
) -> tuple[bool, str]:
    """Restore a backed-up value to a managed shortcut key."""
    return set_binding(key_schema, key_name, backed_up_value)
