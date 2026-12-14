"""Pure, GTK-free vowel key sequence rules and helpers for GeezKey.

Manages the editable vowel forms (1, 2, 3, 4, 5, 7) as 1-to-3-key sequences
in v2 layouts. Form 6 always remains the consonant alone.
"""

from __future__ import annotations

import copy
from typing import Any

from geezkey.core.validation import ALLOWED_KEYS

EDITABLE_VOWEL_FORMS: tuple[int, ...] = (1, 2, 3, 4, 5, 7)
STANDARD_VOWEL_FORMS: frozenset[int] = frozenset({1, 2, 3, 4, 5, 7})

NONE_SENTINEL: str = "__NONE__"

ASSIGNABLE_VOWEL_KEYS: tuple[str, ...] = tuple(
    [f"KEY_{chr(c)}" for c in range(ord("A"), ord("Z") + 1)]
    + [f"KEY_{i}" for i in range(10)]
    + [
        "KEY_MINUS",
        "KEY_EQUAL",
        "KEY_LEFTBRACE",
        "KEY_RIGHTBRACE",
        "KEY_BACKSLASH",
        "KEY_SEMICOLON",
        "KEY_APOSTROPHE",
        "KEY_GRAVE",
        "KEY_COMMA",
        "KEY_DOT",
        "KEY_SLASH",
    ]
)

KEY_SHORT_LABELS: dict[str, str] = {
    **{f"KEY_{chr(c)}": chr(c) for c in range(ord("A"), ord("Z") + 1)},
    **{f"KEY_{i}": str(i) for i in range(10)},
    "KEY_MINUS": "-",
    "KEY_EQUAL": "=",
    "KEY_LEFTBRACE": "[",
    "KEY_RIGHTBRACE": "]",
    "KEY_BACKSLASH": "\\",
    "KEY_SEMICOLON": ";",
    "KEY_APOSTROPHE": "'",
    "KEY_GRAVE": "`",
    "KEY_COMMA": ",",
    "KEY_DOT": ".",
    "KEY_SLASH": "/",
}


def key_to_short_label(evdev_name: str) -> str:
    """Return a short human-readable label for a key (e.g. 'KEY_A' -> 'A')."""
    if evdev_name in KEY_SHORT_LABELS:
        return KEY_SHORT_LABELS[evdev_name]
    if evdev_name.startswith("KEY_"):
        return evdev_name[4:]
    return evdev_name


def key_to_typing_char(evdev_name: str) -> str:
    """Return lowercase typing character for an evdev key (e.g. 'KEY_A' -> 'a')."""
    return key_to_short_label(evdev_name).lower()


def get_vowel_sequences(layout_dict: dict[str, Any] | None) -> dict[int, list[str]]:
    """Return {form_num: [KEY_..., ...]} from vowel_sequences or legacy vowels/double_press."""
    result: dict[int, list[str]] = {}
    if not isinstance(layout_dict, dict):
        return result

    raw_seqs = layout_dict.get("vowel_sequences")
    if isinstance(raw_seqs, dict):
        for form_str, seq in raw_seqs.items():
            try:
                form_num = int(form_str)
            except (ValueError, TypeError):
                continue
            if form_num in EDITABLE_VOWEL_FORMS and isinstance(seq, list) and 1 <= len(seq) <= 3:
                if all(isinstance(k, str) and k in ALLOWED_KEYS and k != "KEY_SPACE" for k in seq):
                    result[form_num] = list(seq)
        return result

    # Legacy fallback: derive from vowels + double_press
    vowels = layout_dict.get("vowels", {})
    if isinstance(vowels, dict):
        for k, v in vowels.items():
            if isinstance(k, str) and type(v) is int and v in EDITABLE_VOWEL_FORMS:
                if k in ALLOWED_KEYS and k != "KEY_SPACE":
                    result[v] = [k]

    dp = layout_dict.get("double_press", {})
    if isinstance(dp, dict):
        for k, v in dp.items():
            if isinstance(k, str) and type(v) is int and v in EDITABLE_VOWEL_FORMS:
                if v not in result and k in ALLOWED_KEYS and k != "KEY_SPACE":
                    result[v] = [k, k]

    return result


def get_all_vowel_keys(layout_dict: dict[str, Any] | None) -> set[str]:
    """Return the set of all physical keys used in any vowel sequence."""
    keys: set[str] = set()
    for seq in get_vowel_sequences(layout_dict).values():
        keys.update(seq)
    return keys


def get_form_for_vowel_key(layout_dict: dict[str, Any] | None, key: str) -> int | None:
    """Return the first vowel form number (1,2,3,4,5,7) whose sequence uses key, or None."""
    if not isinstance(layout_dict, dict) or not isinstance(key, str):
        return None
    seqs = get_vowel_sequences(layout_dict)
    for form_num in EDITABLE_VOWEL_FORMS:
        seq = seqs.get(form_num)
        if seq and key in seq:
            return form_num
    return None


def _key_has_family(layout_dict: dict[str, Any], key: str) -> str | None:
    """Return layer name ('base' or 'shift') if key has a family on that layer, else None."""
    layers = layout_dict.get("layers", {})
    if not isinstance(layers, dict):
        return None
    for layer_name in ("base", "shift"):
        layer = layers.get(layer_name, {})
        if isinstance(layer, dict):
            val = layer.get(key)
            if isinstance(val, list):
                return layer_name
    return None


def _key_has_base_direct(layout_dict: dict[str, Any], key: str) -> bool:
    """Return True if key has a direct character on the base layer."""
    layers = layout_dict.get("layers", {})
    if not isinstance(layers, dict):
        return False
    base_layer = layers.get("base", {})
    if isinstance(base_layer, dict):
        return isinstance(base_layer.get(key), str)
    return False


def _ensure_vowel_sequences_dict(layout_dict: dict[str, Any]) -> dict[str, list[str]]:
    """Materialize layout_dict['vowel_sequences'] from current layout if not yet present."""
    if not isinstance(layout_dict.get("vowel_sequences"), dict):
        seqs = get_vowel_sequences(layout_dict)
        layout_dict["vowel_sequences"] = {
            str(f): list(seqs[f]) for f in EDITABLE_VOWEL_FORMS if f in seqs
        }
    return layout_dict["vowel_sequences"]


def set_vowel_sequence(
    layout_dict: dict[str, Any],
    form: int,
    seq: list[str] | None,
    allow_swap: bool = False,
) -> tuple[bool, str, int | None]:
    """Assign, unassign, or swap a 1-to-3-key sequence for a vowel form in layout_dict.

    Returns (ok, message, conflict_form):
      - conflict_form is set when seq is already used by another form
        and allow_swap is False.
    """
    if form == 6:
        return False, "Form 6 is always the consonant alone and cannot be changed.", None
    if form not in EDITABLE_VOWEL_FORMS:
        return False, f"Invalid vowel form {form}.", None

    # Snapshot current vowel keys before modifying so existing vowel keys (e.g. KEY_A with shift ዐ) stay valid
    current_vowel_keys = get_all_vowel_keys(layout_dict)
    raw_seqs = _ensure_vowel_sequences_dict(layout_dict)
    form_key = str(form)

    # 1. Unassign
    if seq is None or len(seq) == 0:
        if form_key not in raw_seqs:
            return True, f"Form {form} is already unassigned.", None
        if len(raw_seqs) <= 1:
            return False, "At least one vowel form must remain assigned.", None
        raw_seqs.pop(form_key, None)
        return True, f"Form {form} unassigned.", None

    # 2. Validate sequence length and keys
    if not isinstance(seq, list) or not (1 <= len(seq) <= 3):
        return False, "A vowel sequence must have 1 to 3 keys.", None

    for k in seq:
        if not isinstance(k, str) or k not in ALLOWED_KEYS or k == "KEY_SPACE":
            return False, f"Key '{k}' cannot be used in a vowel sequence.", None

    # No-op if unchanged
    if raw_seqs.get(form_key) == seq:
        return True, f"Form {form} unchanged.", None

    # 3. Check for duplicate sequence on another form
    for other_str, other_seq in list(raw_seqs.items()):
        if other_str != form_key and other_seq == seq:
            other_form = int(other_str)
            if not allow_swap:
                seq_str = " + ".join(key_to_short_label(k) for k in seq)
                return (
                    False,
                    f"Sequence {seq_str} is already used by Form {other_form}.",
                    other_form,
                )
            # Perform swap: exchange sequences only
            old_seq = raw_seqs.get(form_key)
            raw_seqs[form_key] = list(seq)
            if old_seq is not None:
                raw_seqs[other_str] = list(old_seq)
            else:
                raw_seqs.pop(other_str, None)
            return True, f"Swapped Form {form} and Form {other_form}.", None

    # 4. Check that newly added keys don't have a family, base direct entry, or break_key
    break_key = layout_dict.get("break_key")
    for k in seq:
        if k in current_vowel_keys:
            continue
        if k == break_key:
            return (
                False,
                f"Key {key_to_short_label(k)} is the break key. Change the break key first.",
                None,
            )
        fam_layer = _key_has_family(layout_dict, k)
        if fam_layer is not None:
            layer_label = "Normal" if fam_layer == "base" else "Shift"
            return (
                False,
                f"Key {key_to_short_label(k)} has a consonant family on the {layer_label} layer. Clear it first.",
                None,
            )
        if _key_has_base_direct(layout_dict, k):
            return (
                False,
                f"Key {key_to_short_label(k)} has a direct character on the Normal layer. Clear it first.",
                None,
            )

    raw_seqs[form_key] = list(seq)
    seq_str = " + ".join(key_to_short_label(k) for k in seq)
    return True, f"Form {form} set to {seq_str}.", None


def migrate_vowel_tables_on_save(layout_dict: dict[str, Any]) -> dict[str, Any]:
    """Migrate layout_dict to use vowel_sequences and remove legacy vowels/double_press."""
    seqs = get_vowel_sequences(layout_dict)
    layout_dict["vowel_sequences"] = {
        str(f): list(seqs[f]) for f in EDITABLE_VOWEL_FORMS if f in seqs
    }
    layout_dict.pop("vowels", None)
    layout_dict.pop("double_press", None)
    return layout_dict


def reset_vowel_keys(
    layout_dict: dict[str, Any], default_layout: dict[str, Any]
) -> tuple[bool, str]:
    """Reset vowel sequences in layout_dict to default_layout values."""
    default_seqs = get_vowel_sequences(default_layout)
    if "vowels" in default_layout:
        layout_dict["vowels"] = copy.deepcopy(default_layout["vowels"])
    if "double_press" in default_layout:
        layout_dict["double_press"] = copy.deepcopy(default_layout["double_press"])
    if "vowel_sequences" in layout_dict or "vowel_sequences" in default_layout:
        layout_dict["vowel_sequences"] = {
            str(f): list(default_seqs[f]) for f in EDITABLE_VOWEL_FORMS if f in default_seqs
        }

    layers = layout_dict.get("layers")
    if isinstance(layers, dict):
        base_layer = layers.get("base")
        if isinstance(base_layer, dict):
            for seq in default_seqs.values():
                for k in seq:
                    base_layer.pop(k, None)

    return True, "Vowel keys reset to default."


def get_vowel_example_consonant(layout_dict: dict[str, Any]) -> tuple[str, list[str]] | None:
    """Return (typing_char, 7_forms_list) for live vowel examples."""
    if not isinstance(layout_dict, dict):
        return None
    base_layer = layout_dict.get("layers", {}).get("base", {})
    if not isinstance(base_layer, dict):
        return None

    h_fam = base_layer.get("KEY_H")
    if isinstance(h_fam, list) and len(h_fam) >= 7:
        return "h", [str(x) for x in h_fam[:7]]

    for k, val in base_layer.items():
        if isinstance(val, list) and len(val) >= 7:
            return key_to_typing_char(k), [str(x) for x in val[:7]]

    return None
