"""Layout schema validation for GeezKey layout files."""

from dataclasses import dataclass, field
import unicodedata

# Linux evdev key names permitted in v1 layouts
ALLOWED_KEYS: frozenset[str] = frozenset({
    *(f"KEY_{chr(c)}" for c in range(ord("A"), ord("Z") + 1)),
    *(f"KEY_{i}" for i in range(10)),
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
    "KEY_SPACE",
})

ALLOWED_TOP_LEVEL_KEYS: frozenset[str] = frozenset({
    "schema_version",
    "name",
    "description",
    "layers",
})

ALLOWED_LAYERS: frozenset[str] = frozenset({
    "base",
    "shift",
})


@dataclass
class ValidationResult:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0


def validate_layout(data: object) -> ValidationResult:
    """Validate a layout data structure against the GeezKey layout v1 specification.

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
            if key not in ALLOWED_TOP_LEVEL_KEYS:
                errors.append(f"{key}: unknown top-level key")

        # 2. schema_version
        if "schema_version" not in data:
            errors.append("schema_version: missing required field")
        else:
            ver = data["schema_version"]
            if type(ver) is not int or ver != 1:
                errors.append(f"schema_version: must be integer 1, got {ver!r}")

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
                    errors.append(f"name: length after trimming must be 1-64 characters, got {len(trimmed)}")
                if any(unicodedata.category(c) == "Cc" for c in name_val):
                    errors.append("name: control characters are not allowed")

        # 4. description
        if "description" in data:
            desc_val = data["description"]
            if not isinstance(desc_val, str):
                errors.append(f"description: must be a string, got {type(desc_val).__name__}")
            elif len(desc_val) > 256:
                errors.append(f"description: max length is 256 characters, got {len(desc_val)}")

        # 5. layers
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

                        if not isinstance(val, str):
                            errors.append(f"{key_path}: value must be a string of exactly one character")
                            continue

                        if len(val) != 1:
                            errors.append(f"{key_path}: value must be exactly one character, got length {len(val)}")
                            continue

                        if unicodedata.category(val) in ("Cc", "Cs"):
                            errors.append(f"{key_path}: control characters and surrogates are not allowed")
                            continue

                        if val.isspace():
                            errors.append(f"{key_path}: whitespace-only values are not allowed")
                            continue

                        if unicodedata.normalize("NFC", val) != val:
                            errors.append(f"{key_path}: value must be in Unicode NFC form")
                            continue

                        if val in seen_outputs:
                            warnings.append(
                                f"layers.{layer_name}: duplicate output character '{val}' on keys '{seen_outputs[val]}' and '{key}'"
                            )
                        else:
                            seen_outputs[val] = str(key)

    except Exception as exc:
        errors.append(f"internal error during validation: {exc}")

    return ValidationResult(errors=errors, warnings=warnings)
