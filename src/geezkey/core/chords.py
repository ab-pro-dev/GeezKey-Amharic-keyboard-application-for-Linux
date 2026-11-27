"""Letter shortcut chords editor operations and validation (step L2c).

Pure Python, GTK-free module for setting, removing, resetting, and validating
customizable letter shortcuts on GeezKey layout dictionaries.
"""

from __future__ import annotations

import copy
from typing import Any
import unicodedata

from geezkey.core.labialized import (
    default_chords,
    effective_chords,
    format_chord_display,
    validate_chord_key,
    validate_chord_value,
)
from geezkey.core.validation import ALLOWED_KEYS

MODIFIER_KEY_NAMES: frozenset[str] = frozenset({
    "KEY_LEFTSHIFT",
    "KEY_RIGHTSHIFT",
    "KEY_LEFTCTRL",
    "KEY_RIGHTCTRL",
    "KEY_LEFTALT",
    "KEY_RIGHTALT",
    "KEY_LEFTMETA",
    "KEY_RIGHTMETA",
    "KEY_CAPSLOCK",
    "KEY_NUMLOCK",
    "KEY_SCROLLLOCK",
})


def check_language_switch_conflict(chord: str) -> tuple[bool, str]:
    """Check whether a chord conflicts with any configured desktop language-switch shortcut.

    Returns (is_conflict, explanation_message).
    """
    try:
        from geezkey.services.shortcut_service import (
            get_current_bindings,
            normalize_binding,
        )

        parts = chord.split("+")
        mods = parts[:-1]
        key_part = parts[-1]
        key_raw = (
            key_part[4:].lower() if key_part.startswith("KEY_") else key_part.lower()
        )
        chord_token = normalize_binding("+".join(mods + [key_raw]))

        current = get_current_bindings()
        for key_tuple in (
            ("org.gnome.desktop.wm.keybindings", "switch-input-source"),
            ("org.gnome.desktop.wm.keybindings", "switch-input-source-backward"),
            ("org.freedesktop.ibus.general.hotkey", "trigger"),
        ):
            bindings = current.get(key_tuple, [])
            for b in bindings:
                if normalize_binding(b) == chord_token:
                    disp = format_chord_display(chord)
                    return (
                        True,
                        f"Shortcut '{disp}' conflicts with the desktop language-switch shortcut ('{b}'). "
                        "Using it for a letter would prevent switching input methods.",
                    )
    except Exception:
        pass
    return False, ""


def get_known_keys(layout: dict[str, Any] | None) -> list[str]:
    """Return sorted list of physical key identifiers known to the layout.

    Collects keys from layout base and shift layers, or falls back to ALLOWED_KEYS.
    Excludes modifier keys.
    """
    keys: set[str] = set()
    if isinstance(layout, dict):
        layers = layout.get("layers", {})
        if isinstance(layers, dict):
            for layer_name in ("base", "shift"):
                layer = layers.get(layer_name)
                if isinstance(layer, dict):
                    keys.update(k for k in layer if k in ALLOWED_KEYS)

    if not keys:
        keys = set(ALLOWED_KEYS)

    # Clean and exclude modifiers
    filtered = [k for k in keys if k not in MODIFIER_KEY_NAMES]

    def key_sort_order(k: str) -> tuple[int, str]:
        # Sort letters first, then digits, then others
        suffix = k[4:] if k.startswith("KEY_") else k
        if len(suffix) == 1 and suffix.isalpha():
            return (0, suffix)
        if len(suffix) == 1 and suffix.isdigit():
            return (1, suffix)
        return (2, suffix)

    return sorted(filtered, key=key_sort_order)


def validate_chord(chord: str, layout: dict[str, Any] | None = None) -> tuple[bool, str]:
    """Validate a chord format, key existence, and ensure no conflict with desktop language-switch.

    Rules:
    - Format: ctrl+shift+KEY_x or ctrl+shift+alt+KEY_x
    - KEY_x must be known to the layout / ALLOWED_KEYS
    - Never a modifier key
    - Refuse language-switch shortcut conflict
    """
    if not isinstance(chord, str):
        return False, f"Chord must be a string, got {type(chord).__name__}"

    parts = chord.split("+")
    key_part = parts[-1]

    if key_part in MODIFIER_KEY_NAMES:
        return False, f"Modifier keys cannot be used in shortcuts: '{key_part}'"

    # Prefix and key syntax validation
    ok, err = validate_chord_key(chord)
    if not ok:
        return False, err

    if key_part not in ALLOWED_KEYS:
        return False, f"Unknown key name: '{key_part}'"

    if layout is not None:
        known = get_known_keys(layout)
        if key_part not in known and key_part not in ALLOWED_KEYS:
            return False, f"Key '{key_part}' is not supported by this layout"

    # Refuse chord that equals configured language-switch shortcut
    is_conflict, conflict_msg = check_language_switch_conflict(chord)
    if is_conflict:
        return False, conflict_msg

    return True, ""


def validate_value(value: Any) -> tuple[bool, str]:
    """Validate shortcut character value (1 to 4 characters, non-control, NFC)."""
    return validate_chord_value(value)


def find_conflict(layout: dict[str, Any] | None, chord: str) -> str | None:
    """Return the existing mapped character for this chord in the layout, or None."""
    if not isinstance(layout, dict):
        return None
    chords = effective_chords(layout)
    return chords.get(chord)


def set_chord(
    layout: dict[str, Any],
    chord: str,
    value: str,
    replace: bool = False,
) -> tuple[bool, str]:
    """Set or update a chord shortcut on a layout.

    Rules:
    - The first edit on a layout WITHOUT a chords field writes the FULL
      current effective table plus the change, so nothing else changes.
    - A chord that already exists is refused unless replace=True.
    - Never raises an unhandled exception.
    """
    if not isinstance(layout, dict):
        return False, "Layout must be a dictionary"

    ok, err = validate_chord(chord, layout)
    if not ok:
        return False, err

    ok, err = validate_value(value)
    if not ok:
        return False, err

    conflict = find_conflict(layout, chord)
    if conflict is not None and not replace:
        disp = format_chord_display(chord)
        return False, f"Shortcut '{disp}' is already assigned to '{conflict}'"

    # First edit rule: write FULL current effective table plus the change
    if "chords" not in layout:
        layout["chords"] = copy.deepcopy(effective_chords(layout))

    layout["chords"][chord] = value
    disp = format_chord_display(chord)
    return True, f"Shortcut {disp} set to {value}"


def remove_chord(layout: dict[str, Any], chord: str) -> tuple[bool, str]:
    """Remove a chord shortcut from a layout.

    Rules:
    - First edit writes the full effective table before removing the entry.
    - Removing the last entry keeps "chords": {} (all unassigned).
      Only reset_chords makes the field absent.
    - Never raises an unhandled exception.
    """
    if not isinstance(layout, dict):
        return False, "Layout must be a dictionary"

    disp = format_chord_display(chord)

    # First edit rule: populate full effective table first
    if "chords" not in layout:
        layout["chords"] = copy.deepcopy(effective_chords(layout))

    if chord in layout["chords"]:
        del layout["chords"][chord]
        # Keeping "chords": {} when empty preserves the explicitly customized state
        return True, f"Shortcut {disp} removed"

    return False, f"Shortcut {disp} is not assigned"


def reset_chords(layout: dict[str, Any]) -> tuple[bool, str]:
    """Remove the 'chords' field from the layout, reverting to default chords."""
    if not isinstance(layout, dict):
        return False, "Layout must be a dictionary"

    layout.pop("chords", None)
    return True, "Reset letter shortcuts to default"
