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

MODIFIER_MAP: dict[str, str] = {
    "super": "<Super>",
    "win": "<Super>",
    "windows": "<Super>",
    "mod4": "<Super>",
    "meta": "<Super>",
    "ctrl": "<Control>",
    "control": "<Control>",
    "primary": "<Control>",
    "alt": "<Alt>",
    "mod1": "<Alt>",
    "shift": "<Shift>",
}

CANONICAL_MODIFIER_ORDER: tuple[str, ...] = ("<Super>", "<Control>", "<Alt>", "<Shift>")

SPECIAL_KEYS: dict[str, str] = {
    "space": "space",
    "tab": "Tab",
    "return": "Return",
    "enter": "Return",
    "escape": "Escape",
    "esc": "Escape",
    "backspace": "BackSpace",
    "delete": "Delete",
    "del": "Delete",
    "home": "Home",
    "end": "End",
    "page_up": "Page_Up",
    "pageup": "Page_Up",
    "page_down": "Page_Down",
    "pagedown": "Page_Down",
    "up": "Up",
    "down": "Down",
    "left": "Left",
    "right": "Right",
    "minus": "minus",
    "-": "minus",
    "equal": "equal",
    "equals": "equal",
    "=": "equal",
    "plus": "plus",
    "+": "plus",
    "comma": "comma",
    ",": "comma",
    "period": "period",
    ".": "period",
    "slash": "slash",
    "/": "slash",
    "semicolon": "semicolon",
    ";": "semicolon",
    "apostrophe": "apostrophe",
    "'": "apostrophe",
    "grave": "grave",
    "`": "grave",
    "bracketleft": "bracketleft",
    "[": "bracketleft",
    "bracketright": "bracketright",
    "]": "bracketright",
    "backslash": "backslash",
    "\\": "backslash",
    "shift_l": "Shift_L",
    "shift_r": "Shift_R",
    "control_l": "Control_L",
    "control_r": "Control_R",
    "alt_l": "Alt_L",
    "alt_r": "Alt_R",
    "super_l": "Super_L",
    "super_r": "Super_R",
    "iso_left_tab": "ISO_Left_Tab",
}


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


def get_gsettings_runner() -> Callable[[list[str]], tuple[int, str, str]]:
    """Return the currently configured gsettings runner callable."""
    return _gsettings_runner


def set_gsettings_runner(
    runner: Callable[[list[str]], tuple[int, str, str]] | None,
) -> None:
    """Set custom gsettings runner callable for test injection.

    Passing None restores the default subprocess runner.
    """
    global _gsettings_runner
    if runner is None:
        _gsettings_runner = _run_gsettings_cmd
    else:
        _gsettings_runner = runner


def normalize_accelerator(text: str) -> tuple[bool, str]:
    """Normalize user input shortcut into canonical GNOME accelerator format.

    Accepts input in either style (<Control>space, Ctrl+Space, ctrl+alt+space,
    Super+Space, Win+space, Shift+F1).
    Returns (True, canonical_gnome_form) with modifiers ordered
    <Super><Control><Alt><Shift> followed by the key name.
    Rejects with (False, error_message): empty input, modifier-only input,
    unknown key names, or duplicated modifiers.
    Never returns a string that GNOME could not parse.
    """
    cleaned = text.strip()
    if not cleaned:
        return False, "Shortcut cannot be empty"

    plus_key = False
    if cleaned.endswith("++") or cleaned.endswith("+ +"):
        plus_key = True
        cleaned = cleaned[:-1].rstrip("+").strip()

    parts = cleaned.replace("<", " ").replace(">", " ").replace("+", " ").split()
    if plus_key:
        parts.append("plus")

    if not parts:
        return False, "Shortcut cannot be empty"

    seen_mods: set[str] = set()
    key_candidate: str | None = None

    for part in parts:
        lower_part = part.lower()
        if lower_part in MODIFIER_MAP:
            mod = MODIFIER_MAP[lower_part]
            if mod in seen_mods:
                return False, f"Duplicate modifier: '{part}'"
            seen_mods.add(mod)
        else:
            if key_candidate is not None:
                return (
                    False,
                    f"Shortcut cannot contain multiple keys: '{key_candidate}' and '{part}'",
                )
            key_candidate = part

    if key_candidate is None:
        return False, "Shortcut must include a key, not just modifiers"

    cand = key_candidate
    cand_lower = cand.lower()
    if len(cand) == 1 and cand.isalpha():
        resolved_key = cand.lower()
    elif len(cand) == 1 and cand.isdigit():
        resolved_key = cand
    elif (
        cand_lower.startswith("f")
        and cand_lower[1:].isdigit()
        and 1 <= int(cand_lower[1:]) <= 24
    ):
        resolved_key = f"F{cand_lower[1:]}"
    elif cand_lower in SPECIAL_KEYS:
        resolved_key = SPECIAL_KEYS[cand_lower]
    else:
        return False, f"Unknown key name: '{key_candidate}'"

    mod_str = "".join(m for m in CANONICAL_MODIFIER_ORDER if m in seen_mods)
    return True, f"{mod_str}{resolved_key}"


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

    runner = get_gsettings_runner()
    for schema, key in managed_keys:
        try:
            rc, stdout, _ = runner(["get", schema, key])
            items = parse_gsettings_list(stdout) if rc == 0 else []
        except Exception:
            items = []

        results[(schema, key)] = items
        results[f"{schema} {key}"] = items
        results[key] = items

    return results


def detect_conflict(
    proposed_binding: str,
    current_bindings: dict[Any, list[str]] | None = None,
    ignore_managed_key: tuple[str, str] | None = (
        "org.gnome.desktop.wm.keybindings",
        "switch-input-source",
    ),
) -> list[str]:
    """Check if proposed_binding conflicts with any current desktop bindings.

    Returns a list of human-readable conflict descriptions (empty = no conflict).
    Ignores ignore_managed_key when specified (defaults to the key GeezKey configures).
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

            # Ignore the key that GeezKey itself manages
            if ignore_managed_key is not None and (schema, key) == ignore_managed_key:
                continue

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
        rc, stdout, _ = get_gsettings_runner()(["get", key_schema, key_name])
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
        rc, _, stderr = get_gsettings_runner()(["set", key_schema, key_name, value])
        if rc == 0:
            return True, ""
        return False, stderr or f"Failed to set {key_schema} {key_name}"
    except Exception as exc:
        return False, str(exc)


def restore_binding(
    key_schema: str, key_name: str, backed_up_value: str
) -> tuple[bool, str]:
    """Restore a backed-up value to a managed shortcut key."""
    val = backed_up_value.strip()
    if not val or val in ("[]", "@as []"):
        val = "@as []"
    return set_binding(key_schema, key_name, val)
