"""Layout format version 2 specification, schema validation, and migration.

Pure Python, GTK-free module supporting vowel-combination keyboard layouts.
Enforces security and privacy standards (no text logging or retention).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
import unicodedata

from geezkey.core.labialized import validate_chord_key, validate_chord_value
from geezkey.core.validation import ALLOWED_KEYS, ALLOWED_LAYERS, ValidationResult

# Permitted top-level keys for v2 layouts
ALLOWED_TOP_LEVEL_KEYS_V2: frozenset[str] = frozenset({
    "schema_version",
    "name",
    "description",
    "vowels",
    "double_press",
    "standalone_vowels",
    "labialized",
    "chords",
    "layers",
})

# Standard default vowel tables
BUNDLED_V2_PATH: Path = Path(__file__).resolve().parent / "data" / "default_layout_v2.json"

DEFAULT_VOWELS_TABLE: dict[str, int] = {
    "KEY_A": 1,
    "KEY_U": 2,
    "KEY_I": 3,
    "KEY_E": 5,
    "KEY_O": 7,
}

DEFAULT_DOUBLE_PRESS_TABLE: dict[str, int] = {
    "KEY_A": 4,
}

# Standalone vowels generated from code points U+12A0..U+12A6 (አ ኡ ኢ ኣ ኤ እ ኦ)
DEFAULT_STANDALONE_VOWELS: list[str] = [chr(0x12A0 + i) for i in range(7)]


def _validate_character(val: Any, path: str, errors: list[str]) -> bool:
    """Validate that val is a single non-control, non-whitespace NFC character."""
    if not isinstance(val, str):
        errors.append(f"{path}: value must be a string, got {type(val).__name__}")
        return False

    if len(val) != 1:
        errors.append(f"{path}: value must be exactly one character, got length {len(val)}")
        return False

    if unicodedata.category(val) in ("Cc", "Cs"):
        errors.append(f"{path}: control characters and surrogates are not allowed")
        return False

    if val.isspace():
        errors.append(f"{path}: whitespace-only values are not allowed")
        return False

    if unicodedata.normalize("NFC", val) != val:
        errors.append(f"{path}: value must be in Unicode NFC form")
        return False

    return True


def validate_layout_v2(data: object) -> ValidationResult:
    """Validate a layout data structure against the GeezKey layout v2 specification.

    Pure function: performs no I/O, never raises an exception, and never mutates input.
    """
    errors: list[str] = []
    warnings: list[str] = []

    try:
        if not isinstance(data, dict):
            errors.append(f"root: must be an object/dict, got {type(data).__name__}")
            return ValidationResult(errors=errors, warnings=warnings)

        # 1. Unknown top-level keys
        for key in data:
            if key not in ALLOWED_TOP_LEVEL_KEYS_V2:
                errors.append(f"{key}: unknown top-level key")

        # 2. schema_version
        if "schema_version" not in data:
            errors.append("schema_version: missing required field")
        else:
            ver = data["schema_version"]
            if type(ver) is not int or ver != 2:
                errors.append(f"schema_version: must be integer 2, got {ver!r}")

        # 3. name
        if "name" not in data:
            errors.append("name: missing required field")
        else:
            name_val = data["name"]
            if not isinstance(name_val, str):
                errors.append(f"name: must be a string, got {type(name_val).__name__}")
            else:
                trimmed = name_val.strip()
                if len(trimmed) < 1 or len(trimmed) > 64:
                    errors.append(
                        f"name: length after trimming must be 1-64 characters, got {len(trimmed)}"
                    )
                if any(unicodedata.category(c) == "Cc" for c in name_val):
                    errors.append("name: control characters are not allowed")

        # 4. description
        if "description" in data:
            desc_val = data["description"]
            if not isinstance(desc_val, str):
                errors.append(f"description: must be a string, got {type(desc_val).__name__}")
            elif len(desc_val) > 256:
                errors.append(f"description: max length is 256 characters, got {len(desc_val)}")

        # 5. vowels
        if "vowels" not in data:
            errors.append("vowels: missing required field")
        elif not isinstance(data["vowels"], dict):
            errors.append(f"vowels: must be an object, got {type(data['vowels']).__name__}")
        elif not data["vowels"]:
            errors.append("vowels: cannot be empty")
        else:
            for v_key, v_order in data["vowels"].items():
                v_path = f"vowels.{v_key}"
                if v_key not in ALLOWED_KEYS:
                    errors.append(f"{v_path}: invalid key name '{v_key}'")
                if type(v_order) is not int or not (1 <= v_order <= 7):
                    errors.append(f"{v_path}: order must be integer in range 1-7, got {v_order!r}")

        # 6. double_press
        if "double_press" in data:
            dp = data["double_press"]
            if not isinstance(dp, dict):
                errors.append(f"double_press: must be an object, got {type(dp).__name__}")
            else:
                for dp_key, dp_order in dp.items():
                    dp_path = f"double_press.{dp_key}"
                    if dp_key not in ALLOWED_KEYS:
                        errors.append(f"{dp_path}: invalid key name '{dp_key}'")
                    if type(dp_order) is not int or not (1 <= dp_order <= 7):
                        errors.append(f"{dp_path}: order must be integer in range 1-7, got {dp_order!r}")

        # 7. standalone_vowels
        if "standalone_vowels" not in data:
            errors.append("standalone_vowels: missing required field")
        elif not isinstance(data["standalone_vowels"], list):
            errors.append(
                f"standalone_vowels: must be a list, got {type(data['standalone_vowels']).__name__}"
            )
        elif len(data["standalone_vowels"]) != 7:
            errors.append(
                f"standalone_vowels: must contain exactly 7 forms, got {len(data['standalone_vowels'])}"
            )
        else:
            for idx, form in enumerate(data["standalone_vowels"]):
                _validate_character(form, f"standalone_vowels[{idx}]", errors)

        # 7.5. labialized (optional reserved section)
        if "labialized" in data:
            lab_val = data["labialized"]
            if not isinstance(lab_val, dict):
                errors.append(f"labialized: must be an object, got {type(lab_val).__name__}")

        # 7.6. chords (optional customizable shortcuts)
        if "chords" in data:
            chords_val = data["chords"]
            if not isinstance(chords_val, dict):
                errors.append(f"chords: must be an object, got {type(chords_val).__name__}")
            else:
                for chord_key, chord_val in chords_val.items():
                    k_ok, k_err = validate_chord_key(chord_key)
                    if not k_ok:
                        errors.append(f"chords: {k_err}")
                    v_ok, v_err = validate_chord_value(chord_val)
                    if not v_ok:
                        errors.append(f"chords.{chord_key}: {v_err}")

        # 8. layers
        if "layers" not in data:
            errors.append("layers: missing required field")
        else:
            layers_val = data["layers"]
            if not isinstance(layers_val, dict):
                errors.append(f"layers: must be an object, got {type(layers_val).__name__}")
            else:
                for layer_name, layer_content in layers_val.items():
                    if layer_name not in ALLOWED_LAYERS:
                        errors.append(
                            f"layers.{layer_name}: unknown layer name (only 'base' and 'shift' are allowed)"
                        )
                        continue

                    if not isinstance(layer_content, dict):
                        errors.append(f"layers.{layer_name}: must be an object, got {type(layer_content).__name__}")
                        continue

                    seen_outputs: dict[str, str] = {}
                    for key, val in layer_content.items():
                        key_path = f"layers.{layer_name}.{key}"

                        if not isinstance(key, str) or key not in ALLOWED_KEYS:
                            errors.append(f"{key_path}: invalid key name '{key}'")

                        if isinstance(val, str):
                            # Direct entry
                            if _validate_character(val, key_path, errors):
                                if val in seen_outputs:
                                    warnings.append(
                                        f"layers.{layer_name}: duplicate output character '{val}' on keys '{seen_outputs[val]}' and '{key}'"
                                    )
                                else:
                                    seen_outputs[val] = str(key)
                        elif isinstance(val, list):
                            # Consonant family (7 forms, or 8 where 8th is optional)
                            if len(val) not in (7, 8):
                                errors.append(
                                    f"{key_path}: family must contain 7 or 8 forms, got {len(val)}"
                                )
                            else:
                                family_seen: set[str] = set()
                                for idx, form in enumerate(val):
                                    if _validate_character(form, f"{key_path}[{idx}]", errors):
                                        if form in family_seen:
                                            warnings.append(
                                                f"{key_path}: duplicate form '{form}' within family at index {idx}"
                                            )
                                        family_seen.add(form)
                                        if form in seen_outputs:
                                            warnings.append(
                                                f"layers.{layer_name}: duplicate character '{form}' on keys '{seen_outputs[form]}' and '{key}'"
                                            )
                                        else:
                                            seen_outputs[form] = str(key)
                        else:
                            errors.append(
                                f"{key_path}: value must be a single character string or a list of 7 or 8 strings, got {type(val).__name__}"
                            )

    except Exception as exc:
        errors.append(f"internal error during validation: {exc}")

    return ValidationResult(errors=errors, warnings=warnings)


def convert_v1_to_v2(data: dict[str, Any]) -> dict[str, Any]:
    """Convert a v1 layout dictionary in-memory to the v2 structure.

    Keeps all characters as direct single-character entries.
    Provides standard default vowel tables and standalone vowels.
    Does not mutate the input dictionary and performs no disk I/O.
    """
    converted = copy.deepcopy(data)
    converted["schema_version"] = 2
    converted.setdefault("vowels", copy.deepcopy(DEFAULT_VOWELS_TABLE))
    converted.setdefault("double_press", copy.deepcopy(DEFAULT_DOUBLE_PRESS_TABLE))
    converted.setdefault("standalone_vowels", copy.deepcopy(DEFAULT_STANDALONE_VOWELS))
    return converted
