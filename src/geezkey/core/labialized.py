"""Natural ua forms and legacy layout validation for import and export."""

from __future__ import annotations

from typing import Any
import unicodedata

from geezkey.core.validation import ALLOWED_KEYS

# 26 base -> labialized pairs (25 unique labialized characters, with ሀ as phonetic alias for ኋ)
BASE_TO_LABIALIZED: dict[str, str] = {
    "ሀ": "ኋ",  # Phonetic alias for ኋ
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


# Additional families with a wa form but no legacy keyboard shortcut.
UA_FORMS = {
    **BASE_TO_LABIALIZED,
    "ሐ": "ሗ", "ሠ": "ሧ", "ቐ": "ቛ", "ዸ": "ዿ", "ጘ": "ጟ", "ጸ": "ጿ",
}


def family_with_ua(forms: list[str]) -> list[str]:
    """Prefer the saved eighth form, falling back to the default ua mapping."""
    if len(forms) == 7 and forms[0] in UA_FORMS:
        return [*forms, UA_FORMS[forms[0]]]
    return forms


def ua_available(sequences: dict[int, list[str]]) -> bool:
    """Respect remapped vowels and existing sequences beginning with ua."""
    return (
        sequences.get(2) == ["KEY_U"]
        and sequences.get(4) == ["KEY_A"]
        and not any(seq[:2] == ["KEY_U", "KEY_A"] for seq in sequences.values())
    )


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
