"""Pure, GTK-free standalone vowel family table rules and validation for GeezKey.

Manages customizable typing tables for standalone vowel families (Normal and
Shift layers) when no consonant is pending.
"""

from __future__ import annotations

import copy
from typing import Any

from geezkey.core.validation import ALLOWED_KEYS
from geezkey.core.vowels import (
    _key_has_base_direct,
    _key_has_family,
    get_all_vowel_keys,
    key_to_short_label,
)

STANDALONE_FORMS: tuple[int, ...] = (1, 2, 3, 4, 5, 6, 7)
STANDALONE_LAYERS: tuple[str, str] = ("normal", "shift")

DEFAULT_STANDALONE_FAMILIES: dict[str, list[str]] = {
    "normal": ["አ", "ኡ", "ኢ", "ኣ", "ኤ", "እ", "ኦ"],
    "shift": ["ዐ", "ዑ", "ዒ", "ዓ", "ዔ", "ዕ", "ዖ"],
}

DEFAULT_STANDALONE_SEQUENCES: dict[str, list[str]] = {
    "1": ["KEY_E"],
    "2": ["KEY_U"],
    "3": ["KEY_I"],
    "4": ["KEY_A"],
    "5": ["KEY_E", "KEY_E"],
    "6": ["KEY_A", "KEY_A"],
    "7": ["KEY_O"],
}


def default_standalone_table(layer: str) -> dict[str, Any]:
    """Return a fresh copy of the default standalone table for 'normal' or 'shift'."""
    if layer not in STANDALONE_LAYERS:
        raise ValueError(f"Unsupported standalone table layer: {layer!r}")
    return {
        "layer": layer,
        "family": list(DEFAULT_STANDALONE_FAMILIES[layer]),
        "sequences": copy.deepcopy(DEFAULT_STANDALONE_SEQUENCES),
    }


def default_standalone_tables() -> list[dict[str, Any]]:
    """Return default standalone tables for both Normal and Shift layers."""
    return [default_standalone_table("normal"), default_standalone_table("shift")]


def get_standalone_tables(layout_dict: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    """Return {layer: table_dict} from layout_dict['standalone_tables'], or {} if absent."""
    result: dict[str, dict[str, Any]] = {}
    if not isinstance(layout_dict, dict):
        return result
    raw = layout_dict.get("standalone_tables")
    if not isinstance(raw, list):
        return result
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        layer = entry.get("layer")
        if layer in STANDALONE_LAYERS and layer not in result:
            result[layer] = entry
    return result


def get_standalone_table(
    layout_dict: dict[str, Any] | None, layer: str
) -> dict[str, Any] | None:
    """Return the standalone table dict for 'normal' or 'shift', or None if absent."""
    return get_standalone_tables(layout_dict).get(layer)


def _get_table_sequences(table: dict[str, Any]) -> dict[int, list[str]]:
    result: dict[int, list[str]] = {}
    raw_seqs = table.get("sequences")
    if not isinstance(raw_seqs, dict):
        return result
    for form_str, seq in raw_seqs.items():
        try:
            form_num = int(form_str)
        except (ValueError, TypeError):
            continue
        if (
            form_num in STANDALONE_FORMS
            and isinstance(seq, list)
            and 1 <= len(seq) <= 3
            and all(isinstance(k, str) and k in ALLOWED_KEYS and k != "KEY_SPACE" for k in seq)
        ):
            result[form_num] = list(seq)
    return result


def add_standalone_table(layout_dict: dict[str, Any], layer: str) -> tuple[bool, str]:
    """Add the default standalone table for 'normal' or 'shift' if missing."""
    if layer not in STANDALONE_LAYERS:
        return False, f"Invalid layer '{layer}'. Must be 'normal' or 'shift'."
    tables = layout_dict.get("standalone_tables")
    if not isinstance(tables, list):
        tables = []
        layout_dict["standalone_tables"] = tables
    for entry in tables:
        if isinstance(entry, dict) and entry.get("layer") == layer:
            return True, f"Standalone {layer} table already exists."
    tables.append(default_standalone_table(layer))
    return True, f"Added {layer} standalone vowel table."


def set_standalone_family(
    layout_dict: dict[str, Any], layer: str, family: list[str]
) -> tuple[bool, str]:
    """Update the 7-character family for a standalone vowel table."""
    if layer not in STANDALONE_LAYERS:
        return False, f"Invalid layer '{layer}'."
    if not isinstance(family, list) or len(family) != 7:
        return False, "A vowel family must have exactly 7 characters."
    for idx, ch in enumerate(family):
        if not isinstance(ch, str) or not (1 <= len(ch) <= 4):
            return False, f"Form {idx + 1} must be 1 to 4 characters."
        if any(ord(c) < 32 or ord(c) == 127 for c in ch):
            return False, f"Form {idx + 1} cannot contain control characters."

    table = get_standalone_table(layout_dict, layer)
    if table is None:
        return False, f"No {layer} standalone vowel table exists in this layout."
    table["family"] = list(family)
    return True, f"Updated {layer} standalone vowel family."


def set_standalone_sequence(
    layout_dict: dict[str, Any],
    layer: str,
    form: int,
    seq: list[str] | None,
    allow_swap: bool = False,
) -> tuple[bool, str, int | None]:
    """Assign, unassign, or swap a 1-to-3-key sequence for a form (1..7) in a standalone table."""
    if layer not in STANDALONE_LAYERS:
        return False, f"Invalid layer '{layer}'.", None
    if form not in STANDALONE_FORMS:
        return False, f"Invalid vowel form {form}.", None

    table = get_standalone_table(layout_dict, layer)
    if table is None:
        return False, f"No {layer} standalone vowel table exists in this layout.", None

    raw_seqs = table.get("sequences")
    if not isinstance(raw_seqs, dict):
        raw_seqs = {}
        table["sequences"] = raw_seqs

    form_key = str(form)
    if seq is None or len(seq) == 0:
        if form_key not in raw_seqs:
            return True, f"Form {form} is already unassigned.", None
        if len(raw_seqs) <= 1:
            return False, "At least one form must remain assigned.", None
        raw_seqs.pop(form_key, None)
        return True, f"Form {form} unassigned.", None

    if not isinstance(seq, list) or not (1 <= len(seq) <= 3):
        return False, "A vowel sequence must have 1 to 3 keys.", None

    for k in seq:
        if not isinstance(k, str) or k not in ALLOWED_KEYS or k == "KEY_SPACE":
            return False, f"Key '{k}' cannot be used in a vowel sequence.", None

    if raw_seqs.get(form_key) == seq:
        return True, f"Form {form} unchanged.", None

    # Check duplicate sequence in the same table -> offer swap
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
            old_seq = raw_seqs.get(form_key)
            raw_seqs[form_key] = list(seq)
            if old_seq is not None:
                raw_seqs[other_str] = list(old_seq)
            else:
                raw_seqs.pop(other_str, None)
            return True, f"Swapped Form {form} and Form {other_form}.", None

    # Sequence keys must be vowel keys or keys without a family (and not break_key)
    vowel_keys = get_all_vowel_keys(layout_dict)
    existing_table_keys: set[str] = {
        k for s in raw_seqs.values() if isinstance(s, list) for k in s
    }
    break_key = layout_dict.get("break_key")
    for k in seq:
        if k in vowel_keys or k in existing_table_keys:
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
                f"Key {key_to_short_label(k)} has a consonant family on {layer_label}. Clear it first.",
                None,
            )
        if layer == "normal" and _key_has_base_direct(layout_dict, k):
            return (
                False,
                f"Key {key_to_short_label(k)} has a direct character on Normal layer. Clear it first.",
                None,
            )

    raw_seqs[form_key] = list(seq)
    return True, f"Form {form} set to {' + '.join(key_to_short_label(k) for k in seq)}.", None


def validate_standalone_tables(layout_dict: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Validate optional layout_dict['standalone_tables']. Returns (errors, warnings)."""
    errors: list[str] = []
    warnings: list[str] = []

    if "standalone_tables" not in layout_dict:
        return errors, warnings

    raw = layout_dict["standalone_tables"]
    if not isinstance(raw, list):
        errors.append(f"standalone_tables: must be a list, got {type(raw).__name__}")
        return errors, warnings

    vowel_keys = get_all_vowel_keys(layout_dict)
    break_key = layout_dict.get("break_key")
    seen_layers: set[str] = set()

    for idx, entry in enumerate(raw):
        prefix = f"standalone_tables[{idx}]"
        if not isinstance(entry, dict):
            errors.append(f"{prefix}: must be an object, got {type(entry).__name__}")
            continue

        layer = entry.get("layer")
        if layer not in STANDALONE_LAYERS:
            errors.append(f"{prefix}.layer: must be 'normal' or 'shift', got {layer!r}")
            continue
        if layer in seen_layers:
            errors.append(f"{prefix}.layer: duplicate standalone table for '{layer}'")
            continue
        seen_layers.add(layer)

        family = entry.get("family")
        if not isinstance(family, list):
            errors.append(f"{prefix}.family: must be a list of 7 characters")
        elif len(family) != 7:
            errors.append(f"{prefix}.family: must contain exactly 7 characters, got {len(family)}")
        else:
            for f_idx, ch in enumerate(family):
                if not isinstance(ch, str) or not (1 <= len(ch) <= 4):
                    errors.append(f"{prefix}.family[{f_idx}]: must be 1 to 4 characters")
                elif any(ord(c) < 32 or ord(c) == 127 for c in ch):
                    errors.append(f"{prefix}.family[{f_idx}]: contains control character")

        seqs = entry.get("sequences")
        if not isinstance(seqs, dict):
            errors.append(f"{prefix}.sequences: must be an object")
            continue

        seen_seqs: dict[tuple[str, ...], str] = {}
        for form_str, seq in seqs.items():
            try:
                form_num = int(form_str)
            except (ValueError, TypeError):
                errors.append(f"{prefix}.sequences.{form_str}: invalid form number")
                continue
            if form_num not in STANDALONE_FORMS:
                errors.append(f"{prefix}.sequences.{form_str}: form must be 1..7")
                continue
            if not isinstance(seq, list) or not (1 <= len(seq) <= 3):
                errors.append(f"{prefix}.sequences.{form_str}: sequence must be a list of 1 to 3 keys")
                continue

            bad_key = False
            for k in seq:
                if not isinstance(k, str) or k not in ALLOWED_KEYS or k == "KEY_SPACE":
                    errors.append(f"{prefix}.sequences.{form_str}: invalid key '{k}'")
                    bad_key = True
                    continue
                if k not in vowel_keys:
                    if k == break_key:
                        errors.append(
                            f"{prefix}.sequences.{form_str}: key '{k}' conflicts with break_key"
                        )
                    elif _key_has_family(layout_dict, k) is not None:
                        errors.append(
                            f"{prefix}.sequences.{form_str}: key '{k}' has a consonant family"
                        )
            if bad_key:
                continue

            seq_tuple = tuple(seq)
            if seq_tuple in seen_seqs:
                errors.append(
                    f"{prefix}.sequences.{form_str}: duplicate sequence shared with form {seen_seqs[seq_tuple]}"
                )
            else:
                seen_seqs[seq_tuple] = str(form_str)

    return errors, warnings
