"""Letter shortcut chords editor operations, validation, and view-model (steps L2c/L2d).

Pure Python, GTK-free module for setting, removing, resetting, and validating
customizable letter shortcuts on GeezKey layout dictionaries.
"""

from __future__ import annotations

import copy
from typing import Any
import unicodedata

from geezkey.core.labialized import (
    effective_chords,
    format_chord_display,
    validate_chord_key,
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
    """Validate a chord format and key existence with friendly user-facing messages.

    Rules:
    - Format: ctrl+shift+KEY_x or ctrl+shift+alt+KEY_x
    - KEY_x must be known to the layout / ALLOWED_KEYS
    - Never a modifier key
    """
    if not isinstance(chord, str):
        return False, "Please choose a valid shortcut combination."

    parts = chord.split("+")
    key_part = parts[-1]

    if key_part in MODIFIER_KEY_NAMES:
        return False, "Modifier keys (Shift, Ctrl, Alt) cannot be used as shortcut keys."

    if not (chord.startswith("ctrl+shift+alt+") or chord.startswith("ctrl+shift+")):
        return False, "Shortcut must use Ctrl+Shift or Ctrl+Shift+Alt."

    if key_part not in ALLOWED_KEYS:
        return False, "Please choose a valid key from the list."

    ok, _ = validate_chord_key(chord)
    if not ok:
        return False, "Please choose a valid shortcut combination."

    if layout is not None:
        known = get_known_keys(layout)
        if key_part not in known and key_part not in ALLOWED_KEYS:
            return False, "That key is not supported by this layout."

    return True, ""


def validate_value(value: Any) -> tuple[bool, str]:
    """Validate shortcut character value with friendly user-facing messages."""
    if not isinstance(value, str):
        return False, "Please enter a valid character."

    if len(value) == 0:
        return False, "Type 1 to 4 characters, or press Choose letter..."

    if len(value) > 4:
        return False, "Use at most 4 characters."

    for c in value:
        cat = unicodedata.category(c)
        if cat in ("Cc", "Cs"):
            return False, "Special control characters cannot be used here."

    if unicodedata.normalize("NFC", value) != value:
        return False, "Please enter standard composed characters."

    return True, ""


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
        return False, "Layout data is invalid."

    ok, err = validate_chord(chord, layout)
    if not ok:
        return False, err

    ok, err = validate_value(value)
    if not ok:
        return False, err

    conflict = find_conflict(layout, chord)
    if conflict is not None and not replace:
        disp = format_chord_display(chord)
        return False, f"Shortcut '{disp}' is already assigned to '{conflict}'."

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
        return False, "Layout data is invalid."

    disp = format_chord_display(chord)

    # First edit rule: populate full effective table first
    if "chords" not in layout:
        layout["chords"] = copy.deepcopy(effective_chords(layout))

    if chord in layout["chords"]:
        del layout["chords"][chord]
        return True, f"Shortcut {disp} removed"

    return False, f"Shortcut {disp} is not assigned."


def reset_chords(layout: dict[str, Any]) -> tuple[bool, str]:
    """Remove the 'chords' field from the layout, reverting to default chords."""
    if not isinstance(layout, dict):
        return False, "Layout data is invalid."

    layout.pop("chords", None)
    return True, "Reset letter shortcuts to default"


class ChordEditorViewModel:
    """GTK-free view-model for the Add/Edit Letter Shortcut dialog."""

    def __init__(
        self,
        layout: dict[str, Any] | None,
        chord: str | None = None,
    ) -> None:
        self.layout: dict[str, Any] = (
            layout if isinstance(layout, dict)
            else {"schema_version": 2, "layers": {"base": {}, "shift": {}}}
        )
        self.original_chord = chord
        self.is_edit = chord is not None
        self.known_keys = get_known_keys(self.layout) or ["KEY_A"]

        if chord:
            self.use_alt = "alt" in chord.split("+")[:-1]
            key_name = chord.split("+")[-1]
            self.key_name = key_name if key_name in self.known_keys else self.known_keys[0]
            chords = effective_chords(self.layout)
            self.output_char = chords.get(chord, "")
        else:
            self.use_alt = False
            self.key_name = self.known_keys[0]
            self.output_char = ""

        # Do not show validation errors when the dialog first opens
        self.touched = False

    @property
    def current_chord(self) -> str:
        prefix = "ctrl+shift+alt+" if self.use_alt else "ctrl+shift+"
        return f"{prefix}{self.key_name}"

    @property
    def key_caps(self) -> list[str]:
        """Return list of key cap labels for the combination (e.g. ['Ctrl', 'Shift', 'L'])."""
        from geezkey.core.v2_editor import KEY_LABEL_MAP

        caps = ["Ctrl", "Shift"]
        if self.use_alt:
            caps.append("Alt")
        key_label = KEY_LABEL_MAP.get(
            self.key_name,
            self.key_name[4:] if self.key_name.startswith("KEY_") else self.key_name,
        )
        caps.append(key_label)
        return caps

    @property
    def validation_error(self) -> str | None:
        ok, err = validate_value(self.output_char.strip())
        if not ok:
            return err
        ok, err = validate_chord(self.current_chord, self.layout)
        if not ok:
            return err
        return None

    @property
    def can_save(self) -> bool:
        return self.validation_error is None

    @property
    def visible_error(self) -> str | None:
        if not self.touched:
            return None
        return self.validation_error

    def set_use_alt(self, use_alt: bool) -> None:
        self.use_alt = use_alt
        self.touched = True

    def set_key_name(self, key_name: str) -> None:
        self.key_name = key_name
        self.touched = True

    def set_output_char(self, text: str) -> None:
        self.output_char = text
        self.touched = True

    def attempt_save(self) -> tuple[str, str]:
        """Validate and check for conflicts before saving.

        Returns (status, message) where status is one of:
        - 'error': validation failed
        - 'confirm_replace': occupied combination needs confirmation
        - 'saved': saved onto self.layout in-memory
        """
        self.touched = True
        err = self.validation_error
        if err is not None:
            return "error", err

        chord = self.current_chord
        value = self.output_char.strip()
        conflict = find_conflict(self.layout, chord)
        if conflict is not None and (not self.is_edit or self.original_chord != chord):
            return "confirm_replace", f"Already assigned to '{conflict}'. Replace it?"

        ok, msg = set_chord(self.layout, chord, value, replace=True)
        if not ok:
            return "error", msg
        return "saved", msg

    def confirm_replace(self) -> tuple[bool, str]:
        """Force save replacing an occupied combination."""
        self.touched = True
        return set_chord(self.layout, self.current_chord, self.output_char.strip(), replace=True)

    def remove(self) -> tuple[bool, str]:
        """Remove the original chord from self.layout."""
        if not self.original_chord:
            return False, "No shortcut selected to remove."
        return remove_chord(self.layout, self.original_chord)
