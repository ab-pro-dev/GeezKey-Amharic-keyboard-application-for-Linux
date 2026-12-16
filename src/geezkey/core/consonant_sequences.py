"""Pure, GTK-free consonant sequence (digraph/trigraph) and break-key rules.

Supports 2- or 3-key Normal-layer consonant sequences pointing to a target
family (key + layer), and a single break key that commits a pending consonant.
"""

from __future__ import annotations

import copy
from typing import Any

from geezkey.core.validation import ALLOWED_KEYS, ALLOWED_LAYERS
from geezkey.core.vowels import (
    get_all_vowel_keys,
    key_to_short_label,
    key_to_typing_char,
)

DEFAULT_BREAK_KEY: str = "KEY_APOSTROPHE"


def get_consonant_sequences(layout_dict: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Return normalized list of {keys: [...], target: {key, layer}} from layout_dict."""
    if not isinstance(layout_dict, dict):
        return []
    raw = layout_dict.get("consonant_sequences")
    if not isinstance(raw, list):
        return []
    result: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        keys = item.get("keys")
        target = item.get("target")
        if (
            isinstance(keys, list)
            and len(keys) in (2, 3)
            and all(isinstance(k, str) and k in ALLOWED_KEYS for k in keys)
            and isinstance(target, dict)
            and isinstance(target.get("key"), str)
            and target.get("key") in ALLOWED_KEYS
            and target.get("layer") in ALLOWED_LAYERS
        ):
            result.append(
                {
                    "keys": list(keys),
                    "target": {"key": target["key"], "layer": target["layer"]},
                }
            )
    return result


def get_break_key(layout_dict: dict[str, Any] | None) -> str | None:
    """Return break_key evdev name if set and valid, else None."""
    if not isinstance(layout_dict, dict):
        return None
    bk = layout_dict.get("break_key")
    if isinstance(bk, str) and bk in ALLOWED_KEYS and bk != "KEY_SPACE":
        return bk
    return None


def _has_family(layout_dict: dict[str, Any], layer: str, key: str) -> bool:
    layers = layout_dict.get("layers", {})
    if not isinstance(layers, dict):
        return False
    layer_dict = layers.get(layer, {})
    if not isinstance(layer_dict, dict):
        return False
    val = layer_dict.get(key)
    return isinstance(val, list) and len(val) >= 7


def _has_family_any_layer(layout_dict: dict[str, Any], key: str) -> str | None:
    for layer_name in ("base", "shift"):
        if _has_family(layout_dict, layer_name, key):
            return layer_name
    return None


def get_family_keys_for_layer(layout_dict: dict[str, Any] | None, layer: str) -> list[tuple[str, str]]:
    """Return sorted [(evdev_key, first_form_char), ...] for keys with a family on layer."""
    if not isinstance(layout_dict, dict) or layer not in ALLOWED_LAYERS:
        return []
    layer_dict = layout_dict.get("layers", {}).get(layer, {})
    if not isinstance(layer_dict, dict):
        return []
    items: list[tuple[str, str]] = []
    for k, val in layer_dict.items():
        if isinstance(k, str) and k in ALLOWED_KEYS and isinstance(val, list) and len(val) >= 7:
            items.append((k, str(val[0])))
    items.sort(key=lambda pair: key_to_short_label(pair[0]))
    return items


def validate_consonant_sequences_and_break_key(
    data: dict[str, Any], errors: list[str]
) -> None:
    """Validate optional consonant_sequences and break_key fields on a v2 layout dict."""
    if "consonant_sequences" in data:
        raw = data["consonant_sequences"]
        if not isinstance(raw, list):
            errors.append(
                f"consonant_sequences: must be a list, got {type(raw).__name__}"
            )
        else:
            seen_seqs: set[tuple[str, ...]] = set()
            for idx, item in enumerate(raw):
                path = f"consonant_sequences[{idx}]"
                if not isinstance(item, dict):
                    errors.append(f"{path}: must be an object, got {type(item).__name__}")
                    continue
                keys = item.get("keys")
                if not isinstance(keys, list) or len(keys) not in (2, 3):
                    errors.append(f"{path}.keys: must be a list of 2 or 3 keys")
                else:
                    valid_keys = True
                    for k_idx, k in enumerate(keys):
                        if not isinstance(k, str) or k not in ALLOWED_KEYS or k == "KEY_SPACE":
                            errors.append(f"{path}.keys[{k_idx}]: invalid key name '{k}'")
                            valid_keys = False
                        elif not _has_family(data, "base", k):
                            errors.append(
                                f"{path}.keys[{k_idx}]: key '{k}' must have a consonant family on the Normal layer"
                            )
                    if valid_keys:
                        seq_tup = tuple(keys)
                        if seq_tup in seen_seqs:
                            errors.append(
                                f"{path}: duplicate consonant sequence {list(seq_tup)}"
                            )
                        else:
                            seen_seqs.add(seq_tup)

                target = item.get("target")
                if not isinstance(target, dict):
                    errors.append(f"{path}.target: must be an object")
                else:
                    t_key = target.get("key")
                    t_layer = target.get("layer")
                    if t_layer not in ALLOWED_LAYERS:
                        errors.append(
                            f"{path}.target.layer: must be 'base' or 'shift', got {t_layer!r}"
                        )
                    elif not isinstance(t_key, str) or t_key not in ALLOWED_KEYS:
                        errors.append(f"{path}.target.key: invalid key name '{t_key}'")
                    elif not _has_family(data, t_layer, t_key):
                        errors.append(
                            f"{path}.target: {t_layer}.{t_key} must have a consonant family"
                        )

    if "break_key" in data and data["break_key"] is not None:
        bk = data["break_key"]
        if not isinstance(bk, str) or bk not in ALLOWED_KEYS or bk == "KEY_SPACE":
            errors.append(f"break_key: invalid key name '{bk}'")
        else:
            fam_layer = _has_family_any_layer(data, bk)
            if fam_layer is not None:
                errors.append(
                    f"break_key: '{bk}' cannot have a consonant family (found on {fam_layer} layer)"
                )
            if bk in get_all_vowel_keys(data):
                errors.append(
                    f"break_key: '{bk}' cannot be a vowel-sequence key"
                )


def _validate_sequence_entry(
    layout_dict: dict[str, Any],
    keys: list[str],
    target_key: str,
    target_layer: str,
    exclude_index: int | None = None,
) -> tuple[bool, str]:
    if not isinstance(keys, list) or len(keys) not in (2, 3):
        return False, "Pick 2 or 3 keys for the sequence."
    for k in keys:
        if not isinstance(k, str) or k not in ALLOWED_KEYS or k == "KEY_SPACE":
            return False, f"Key '{k}' cannot be used in a consonant sequence."
        if not _has_family(layout_dict, "base", k):
            return (
                False,
                f"Key {key_to_short_label(k)} must have a consonant family on the Normal layer.",
            )

    if target_layer not in ALLOWED_LAYERS:
        return False, "Target layer must be Normal or Shift."
    if not _has_family(layout_dict, target_layer, target_key):
        layer_lbl = "Normal" if target_layer == "base" else "Shift"
        return (
            False,
            f"Target {key_to_short_label(target_key)} ({layer_lbl}) does not have a consonant family.",
        )

    existing = get_consonant_sequences(layout_dict)
    for idx, entry in enumerate(existing):
        if exclude_index is not None and idx == exclude_index:
            continue
        if entry["keys"] == keys:
            seq_lbl = " + ".join(key_to_typing_char(k) for k in keys)
            return False, f"The sequence '{seq_lbl}' already exists."

    return True, ""


def add_consonant_sequence(
    layout_dict: dict[str, Any],
    keys: list[str],
    target_key: str,
    target_layer: str,
) -> tuple[bool, str]:
    """Add a new consonant sequence to layout_dict."""
    ok, err = _validate_sequence_entry(layout_dict, keys, target_key, target_layer)
    if not ok:
        return False, err

    cseqs = layout_dict.setdefault("consonant_sequences", [])
    if not isinstance(cseqs, list):
        cseqs = []
        layout_dict["consonant_sequences"] = cseqs
    cseqs.append(
        {"keys": list(keys), "target": {"key": target_key, "layer": target_layer}}
    )
    return True, "Consonant sequence added."


def update_consonant_sequence(
    layout_dict: dict[str, Any],
    index: int,
    keys: list[str],
    target_key: str,
    target_layer: str,
) -> tuple[bool, str]:
    """Update an existing consonant sequence at index."""
    cseqs = layout_dict.get("consonant_sequences")
    if not isinstance(cseqs, list) or not (0 <= index < len(cseqs)):
        return False, "Sequence not found."

    ok, err = _validate_sequence_entry(
        layout_dict, keys, target_key, target_layer, exclude_index=index
    )
    if not ok:
        return False, err

    cseqs[index] = {
        "keys": list(keys),
        "target": {"key": target_key, "layer": target_layer},
    }
    return True, "Consonant sequence updated."


def remove_consonant_sequence(layout_dict: dict[str, Any], index: int) -> tuple[bool, str]:
    """Remove consonant sequence at index."""
    cseqs = layout_dict.get("consonant_sequences")
    if not isinstance(cseqs, list) or not (0 <= index < len(cseqs)):
        return False, "Sequence not found."
    cseqs.pop(index)
    return True, "Consonant sequence removed."


def set_break_key(layout_dict: dict[str, Any], key: str | None) -> tuple[bool, str]:
    """Set or clear the break key."""
    if key is None:
        layout_dict["break_key"] = None
        return True, "Break key cleared."
    if not isinstance(key, str) or key not in ALLOWED_KEYS or key == "KEY_SPACE":
        return False, f"Key '{key}' cannot be used as the break key."
    fam_layer = _has_family_any_layer(layout_dict, key)
    if fam_layer is not None:
        layer_lbl = "Normal" if fam_layer == "base" else "Shift"
        return (
            False,
            f"Key {key_to_short_label(key)} has a consonant family on the {layer_lbl} layer. Clear it first.",
        )
    if key in get_all_vowel_keys(layout_dict):
        return (
            False,
            f"Key {key_to_short_label(key)} is a vowel key. Choose another key.",
        )
    layout_dict["break_key"] = key
    return True, f"Break key set to {key_to_short_label(key)}."


def reset_consonant_sequences(
    layout_dict: dict[str, Any], default_layout: dict[str, Any]
) -> tuple[bool, str]:
    """Reset consonant_sequences and break_key to default_layout values."""
    if "consonant_sequences" in default_layout:
        layout_dict["consonant_sequences"] = copy.deepcopy(
            default_layout["consonant_sequences"]
        )
    else:
        layout_dict.pop("consonant_sequences", None)

    if "break_key" in default_layout:
        layout_dict["break_key"] = default_layout["break_key"]
    else:
        layout_dict.pop("break_key", None)

    return True, "Consonant sequences and break key reset to default."
