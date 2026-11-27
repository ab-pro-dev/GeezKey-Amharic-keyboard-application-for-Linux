"""Labialized letter keyboard shortcut mapping and validation.

Pure Python, GTK-free and IBus-free module for computing and validating
customizable labialized shortcut chords (e.g. Ctrl+Shift+KEY_L -> ሏ).
"""

from __future__ import annotations

from typing import Any
import unicodedata

from geezkey.core.validation import ALLOWED_KEYS

# 26 base -> labialized pairs (25 unique labialized characters, with ሀ as phonetic alias for ኋ)
BASE_TO_LABIALIZED: dict[str, str] = {
    "ሀ": "ኋ",  # Phonetic alias for ኋ (user shortcut Ctrl+Shift+H)
    "ኀ": "ኋ",
    "ለ": "ሏ",
    "መ": "ሟ",
    "ረ": "ሯ",
    "ሰ": "ሷ",
    "ሸ": "ሿ",
    "ቀ": "ቋ",
    "በ": "ቧ",
    "ቨ": "ቯ",
    "ተ": "ቷ",
    "ቸ": "ቿ",
    "ነ": "ኗ",
    "ኘ": "ኟ",
    "ከ": "ኳ",
    "ኸ": "ዃ",
    "ዘ": "ዟ",
    "ዠ": "ዧ",
    "ደ": "ዷ",
    "ጀ": "ጇ",
    "ገ": "ጓ",
    "ጠ": "ጧ",
    "ጨ": "ጯ",
    "ጰ": "ጷ",
    "ፈ": "ፏ",
    "ፐ": "ፗ",
}

VALID_MODIFIER_PREFIXES: tuple[str, ...] = (
    "ctrl+shift+alt+",
    "ctrl+shift+",
)


def default_chords(layout: dict[str, Any] | None) -> dict[str, str]:
    """Compute default chord mappings from a layout's consonant families.

    Normal (base) layer -> "ctrl+shift+<KEY>"
    Shift layer -> "ctrl+shift+alt+<KEY>"
    """
    if not isinstance(layout, dict):
        return {}

    layers = layout.get("layers")
    if not isinstance(layers, dict):
        return {}

    chords: dict[str, str] = {}

    # Base layer -> ctrl+shift+<KEY>
    base_layer = layers.get("base")
    if isinstance(base_layer, dict):
        for key, val in base_layer.items():
            first_char: str | None = None
            if isinstance(val, list) and len(val) > 0 and isinstance(val[0], str):
                first_char = val[0]
            elif isinstance(val, str) and len(val) == 1:
                first_char = val

            if first_char and first_char in BASE_TO_LABIALIZED:
                chord = f"ctrl+shift+{key}"
                chords[chord] = BASE_TO_LABIALIZED[first_char]

    # Shift layer -> ctrl+shift+alt+<KEY>
    shift_layer = layers.get("shift")
    if isinstance(shift_layer, dict):
        for key, val in shift_layer.items():
            first_char = None
            if isinstance(val, list) and len(val) > 0 and isinstance(val[0], str):
                first_char = val[0]
            elif isinstance(val, str) and len(val) == 1:
                first_char = val

            if first_char and first_char in BASE_TO_LABIALIZED:
                chord = f"ctrl+shift+alt+{key}"
                chords[chord] = BASE_TO_LABIALIZED[first_char]

    return chords


def effective_chords(layout: dict[str, Any] | None) -> dict[str, str]:
    """Get the effective chord mapping for a layout.

    This is the ONLY function engine and UI use to get chords.
    - If layout has no "chords" key (field absent): returns default_chords(layout)
    - If layout has "chords" key (field present): returns exactly that dictionary
      (missing entries mean unassigned, empty dict means all unassigned)
    """
    if not isinstance(layout, dict):
        return {}

    if "chords" in layout:
        chords_field = layout["chords"]
        if isinstance(chords_field, dict):
            return dict(chords_field)
        return {}

    return default_chords(layout)


def validate_chord_key(chord: str) -> tuple[bool, str]:
    """Validate a chord key string.

    Returns (is_valid, error_message).
    Valid format: 'ctrl+shift+KEY_X' or 'ctrl+shift+alt+KEY_X' where KEY_X in ALLOWED_KEYS.
    """
    if not isinstance(chord, str):
        return False, f"chord key must be a string, got {type(chord).__name__}"

    prefix_found: str | None = None
    for pfx in VALID_MODIFIER_PREFIXES:
        if chord.startswith(pfx):
            prefix_found = pfx
            break

    if prefix_found is None:
        return (
            False,
            f"invalid chord modifier prefix in '{chord}'; must start with 'ctrl+shift+' or 'ctrl+shift+alt+'",
        )

    key_part = chord[len(prefix_found):]
    if key_part not in ALLOWED_KEYS:
        return False, f"invalid key name '{key_part}' in chord '{chord}'"

    return True, ""


def validate_chord_value(value: Any) -> tuple[bool, str]:
    """Validate a chord replacement value.

    Returns (is_valid, error_message).
    Value must be a string of 1 to 4 characters, no control characters or surrogates.
    """
    if not isinstance(value, str):
        return False, f"chord value must be a string, got {type(value).__name__}"

    if len(value) < 1 or len(value) > 4:
        return False, f"chord value length must be 1 to 4 characters, got {len(value)}"

    for c in value:
        cat = unicodedata.category(c)
        if cat in ("Cc", "Cs"):
            return False, f"control characters and surrogates are not allowed: U+{ord(c):04X}"

    if unicodedata.normalize("NFC", value) != value:
        return False, "chord value must be in Unicode NFC form"

    return True, ""


def format_chord_display(chord: str) -> str:
    """Format a chord string for human display (e.g. 'Ctrl+Shift+L' or 'Ctrl+Shift+Alt+T')."""
    if not isinstance(chord, str):
        return str(chord)

    prefix = ""
    key_part = chord
    if chord.startswith("ctrl+shift+alt+"):
        prefix = "Ctrl+Shift+Alt+"
        key_part = chord[len("ctrl+shift+alt+"):]
    elif chord.startswith("ctrl+shift+"):
        prefix = "Ctrl+Shift+"
        key_part = chord[len("ctrl+shift+"):]

    try:
        from geezkey.core.v2_editor import KEY_LABEL_MAP
        key_name = KEY_LABEL_MAP.get(key_part, key_part[4:] if key_part.startswith("KEY_") else key_part)
    except Exception:
        key_name = key_part[4:] if key_part.startswith("KEY_") else key_part

    return f"{prefix}{key_name}"


# Re-export core chord editor functions for convenience
def set_chord(layout: dict[str, Any], chord: str, value: str, replace: bool = False) -> tuple[bool, str]:
    from geezkey.core.chords import set_chord as _set_chord
    return _set_chord(layout, chord, value, replace=replace)


def remove_chord(layout: dict[str, Any], chord: str) -> tuple[bool, str]:
    from geezkey.core.chords import remove_chord as _remove_chord
    return _remove_chord(layout, chord)


def reset_chords(layout: dict[str, Any]) -> tuple[bool, str]:
    from geezkey.core.chords import reset_chords as _reset_chords
    return _reset_chords(layout)


def find_conflict(layout: dict[str, Any] | None, chord: str) -> str | None:
    from geezkey.core.chords import find_conflict as _find_conflict
    return _find_conflict(layout, chord)


def validate_chord(chord: str, layout: dict[str, Any] | None = None) -> tuple[bool, str]:
    from geezkey.core.chords import validate_chord as _validate_chord
    return _validate_chord(chord, layout=layout)


def validate_value(value: Any) -> tuple[bool, str]:
    return validate_chord_value(value)

