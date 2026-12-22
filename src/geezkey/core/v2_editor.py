"""Layout v2 session editor and family manipulation module.

GTK-free, IBus-free pure Python module managing in-memory editing of
schema_version 2 vowel-combination layouts.
Follows strict security and privacy standards (no text logging or storage).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
import importlib.resources
import json
from pathlib import Path
from typing import Any, Sequence

from geezkey.core.consonant_sequences import (
    add_consonant_sequence as _add_consonant_sequence,
    get_break_key as _get_break_key,
    get_consonant_sequences as _get_consonant_sequences,
    get_family_keys_for_layer as _get_family_keys_for_layer,
    remove_consonant_sequence as _remove_consonant_sequence,
    reset_consonant_sequences as _reset_consonant_sequences,
    set_break_key as _set_break_key,
    update_consonant_sequence as _update_consonant_sequence,
)
from geezkey.core.layout_v2 import BUNDLED_V2_PATH, validate_layout_v2
from geezkey.core.standalone_tables import (
    add_standalone_table as _add_standalone_table,
    get_standalone_table as _get_standalone_table,
    set_standalone_family as _set_standalone_family,
    set_standalone_sequence as _set_standalone_sequence,
)
from geezkey.core.validation import ALLOWED_KEYS, ALLOWED_LAYERS
from geezkey.core.vowels import (
    get_all_vowel_keys as _get_all_vowel_keys,
    get_form_for_vowel_key as _get_form_for_vowel_key,
    get_vowel_example_consonant as _get_vowel_example_consonant,
    get_vowel_sequences as _get_vowel_sequences,
    migrate_vowel_tables_on_save as _migrate_vowel_tables_on_save,
    reset_vowel_keys as _reset_vowel_keys,
    set_vowel_sequence as _set_vowel_sequence,
)

KEY_LABEL_MAP: dict[str, str] = {
    "KEY_GRAVE": "`",
    "KEY_1": "1",
    "KEY_2": "2",
    "KEY_3": "3",
    "KEY_4": "4",
    "KEY_5": "5",
    "KEY_6": "6",
    "KEY_7": "7",
    "KEY_8": "8",
    "KEY_9": "9",
    "KEY_0": "0",
    "KEY_MINUS": "-",
    "KEY_EQUAL": "=",
    "KEY_Q": "Q",
    "KEY_W": "W",
    "KEY_E": "E",
    "KEY_R": "R",
    "KEY_T": "T",
    "KEY_Y": "Y",
    "KEY_U": "U",
    "KEY_I": "I",
    "KEY_O": "O",
    "KEY_P": "P",
    "KEY_LEFTBRACE": "[",
    "KEY_RIGHTBRACE": "]",
    "KEY_BACKSLASH": "\\",
    "KEY_A": "A",
    "KEY_S": "S",
    "KEY_D": "D",
    "KEY_F": "F",
    "KEY_G": "G",
    "KEY_H": "H",
    "KEY_J": "J",
    "KEY_K": "K",
    "KEY_L": "L",
    "KEY_SEMICOLON": ";",
    "KEY_APOSTROPHE": "'",
    "KEY_Z": "Z",
    "KEY_X": "X",
    "KEY_C": "C",
    "KEY_V": "V",
    "KEY_B": "B",
    "KEY_N": "N",
    "KEY_M": "M",
    "KEY_COMMA": ",",
    "KEY_DOT": ".",
    "KEY_SLASH": "/",
    "KEY_SPACE": "Space",
}


@dataclass(frozen=True)
class V2PanelState:
    """State descriptor for the v2 key editor panel."""

    layer: str
    layer_display: str
    key: str
    key_label: str
    title: str
    entry_type: str
    actions: list[str]
    button_labels: dict[str, str]
    show_forms: bool


def decide_panel_state(
    layer: str,
    key: str,
    entry: Any,
    label: str | None = None,
) -> V2PanelState:
    """Decide panel title, displayed forms, and allowed actions from layer, key, entry.

    Pure function testable without GTK or display.
    """
    layer_display = "Shift Layer" if layer == "shift" else "Normal Layer"
    short_label = label or KEY_LABEL_MAP.get(key, key)
    title = f"{short_label} ({key}) - {layer_display}"

    if (
        isinstance(entry, list)
        and len(entry) >= 7
        and any(isinstance(x, str) and x for x in entry)
    ):
        entry_type = "family"
        actions = ["replace_family", "clear_key", "reset_key"]
        button_labels = {
            "replace_family": "Replace whole family",
            "clear_key": "Clear key",
            "reset_key": "Reset key to default",
        }
        show_forms = True
    elif isinstance(entry, str) and len(entry) == 1 and not entry.isspace():
        entry_type = "direct"
        actions = ["change", "clear_key", "reset_key"]
        button_labels = {
            "change": "Change",
            "clear_key": "Clear key",
            "reset_key": "Reset key to default",
        }
        show_forms = False
    else:
        entry_type = "empty"
        actions = ["assign_family", "assign_character"]
        button_labels = {
            "assign_family": "Assign a family",
            "assign_character": "Assign a character",
        }
        show_forms = False

    return V2PanelState(
        layer=layer,
        layer_display=layer_display,
        key=key,
        key_label=short_label,
        title=title,
        entry_type=entry_type,
        actions=actions,
        button_labels=button_labels,
        show_forms=show_forms,
    )



def load_bundled_v2_default() -> dict[str, Any]:
    """Load the bundled default_layout_v2.json via importlib.resources."""
    try:
        content = (
            importlib.resources.files("geezkey.core")
            .joinpath("data", "default_layout_v2.json")
            .read_text(encoding="utf-8")
        )
        return json.loads(content)
    except Exception:
        if BUNDLED_V2_PATH.is_file():
            with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        raise RuntimeError("Bundled default_layout_v2.json could not be loaded")


def decide_reset_status_message(
    action: str, is_dirty: bool, key_name: str | None = None
) -> str:
    """Return appropriate user feedback message after a reset action.

    When nothing differs from the saved layout (is_dirty is False),
    returns 'Already at default.'.
    When the layout differs (is_dirty is True), returns a message with 'Save to apply'.
    """
    if not is_dirty:
        return "Already at default."

    if action == "reset_all":
        return "All key assignments reset to default (in-memory). Save to apply."
    elif action == "reset_key":
        if key_name:
            return f"Key '{key_name}' reset to default (in-memory). Save to apply."
        return "Key reset to default (in-memory). Save to apply."

    return "Reset applied (in-memory). Save to apply."


class V2LayoutEditSession:
    """In-memory layout editing session for schema_version 2 layouts."""

    def __init__(
        self,
        layout_dict: dict[str, Any],
        default_layout_dict: dict[str, Any] | None = None,
    ) -> None:
        self.load(layout_dict, default_layout_dict)

    def load(
        self,
        layout_dict: dict[str, Any],
        default_layout_dict: dict[str, Any] | None = None,
    ) -> None:
        """Load or reload the working layout and reference default layout."""
        if default_layout_dict is not None:
            self._default = copy.deepcopy(default_layout_dict)
        else:
            self._default = load_bundled_v2_default()

        # Sanitize working layout to ensure 7-form families and required sections
        sanitized = copy.deepcopy(layout_dict)
        sanitized["schema_version"] = 2
        layers = sanitized.setdefault("layers", {})
        if not isinstance(layers, dict):
            sanitized["layers"] = {}
            layers = sanitized["layers"]

        for layer_name in ("base", "shift"):
            layer = layers.setdefault(layer_name, {})
            if isinstance(layer, dict):
                for k, v in list(layer.items()):
                    if isinstance(v, list) and len(v) >= 7:
                        layer[k] = list(v[:7])

        self._initial = copy.deepcopy(sanitized)
        self._current = copy.deepcopy(sanitized)

    @property
    def is_dirty(self) -> bool:
        """Return True if in-memory copy differs from initially loaded copy."""
        return self._current != self._initial

    def is_editable_key(self, key: str) -> bool:
        """Return True if the key can be assigned or edited as a consonant/direct key.

        Any key used in any vowel sequence is reserved for vowel typing.
        """
        if not isinstance(key, str) or key not in ALLOWED_KEYS:
            return False

        return key not in _get_all_vowel_keys(self._current)

    def get_entry(self, layer: str, key: str) -> list[str] | str | None:
        """Return the current assignment for a key on a layer.

        Returns a 7-form list for consonant families, a 1-character string for
        direct entries, or None if unmapped or invalid.
        """
        if layer not in ALLOWED_LAYERS or key not in ALLOWED_KEYS:
            return None

        layer_dict = self._current.get("layers", {}).get(layer, {})
        val = layer_dict.get(key)
        if isinstance(val, list):
            return list(val[:7])
        if isinstance(val, str):
            return val
        return None

    def set_family(
        self, layer: str, key: str, forms: Sequence[str]
    ) -> tuple[bool, str]:
        """Assign an Ethiopic syllable family (7 forms) to a key on a layer."""
        if layer not in ALLOWED_LAYERS:
            return False, f"Invalid layer '{layer}' (must be 'base' or 'shift')"
        if not isinstance(key, str) or key not in ALLOWED_KEYS:
            return False, f"Key '{key}' is not an allowed key"
        if not self.is_editable_key(key):
            return False, "This key is a vowel key. Change it in Vowel keys first."
        if key == _get_break_key(self._current):
            return False, "This key is the break key. Change it in Consonant sequences first."

        if not isinstance(forms, (list, tuple)) or len(forms) < 7:
            return False, "Family must contain at least 7 forms"

        forms_7 = list(forms[:7])
        for i, form in enumerate(forms_7):
            if not isinstance(form, str) or len(form) != 1 or form.isspace():
                return False, f"Form {i + 1} must be a single non-whitespace character"

        layer_dict = self._current.setdefault("layers", {}).setdefault(layer, {})
        layer_dict[key] = forms_7
        return True, f"Assigned family '{forms_7[0]}' to {layer}.{key}"

    def set_form(
        self, layer: str, key: str, index: int, char: str
    ) -> tuple[bool, str]:
        """Update a single form in an existing family assignment."""
        if layer not in ALLOWED_LAYERS:
            return False, f"Invalid layer '{layer}' (must be 'base' or 'shift')"
        if not isinstance(key, str) or key not in ALLOWED_KEYS:
            return False, f"Key '{key}' is not an allowed key"
        if not self.is_editable_key(key):
            return False, "This key is a vowel key. Change it in Vowel keys first."
        if key == _get_break_key(self._current):
            return False, "This key is the break key. Change it in Consonant sequences first."

        if not isinstance(char, str) or len(char) != 1 or char.isspace():
            return False, "Form character must be a single non-whitespace character"

        if 1 <= index <= 7:
            idx = index - 1
        elif 0 <= index <= 6:
            idx = index
        else:
            return False, f"Form index {index} out of range (expected 1 to 7 or 0 to 6)"

        layer_dict = self._current.setdefault("layers", {}).setdefault(layer, {})
        entry = layer_dict.get(key)
        if not isinstance(entry, list) or len(entry) < 7:
            return False, f"Key '{key}' does not have a family assigned on layer '{layer}'"

        updated = list(entry[:7])
        updated[idx] = char
        layer_dict[key] = updated
        return True, f"Updated form {idx + 1} of {layer}.{key} to '{char}'"

    def set_direct(self, layer: str, key: str, char: str) -> tuple[bool, str]:
        """Set a single-character direct mapping on a key."""
        if layer not in ALLOWED_LAYERS:
            return False, f"Invalid layer '{layer}' (must be 'base' or 'shift')"
        if not isinstance(key, str) or key not in ALLOWED_KEYS:
            return False, f"Key '{key}' is not an allowed key"
        if not self.is_editable_key(key):
            return False, "This key is a vowel key. Change it in Vowel keys first."
        if key == _get_break_key(self._current):
            return False, "This key is the break key. Change it in Consonant sequences first."

        if not isinstance(char, str) or len(char) != 1 or char.isspace():
            return False, "Direct character must be a single non-whitespace character"

        layer_dict = self._current.setdefault("layers", {}).setdefault(layer, {})
        layer_dict[key] = char
        return True, f"Set direct character '{char}' on {layer}.{key}"

    def clear(self, layer: str, key: str) -> tuple[bool, str]:
        """Clear any assignment for key on layer."""
        if layer not in ALLOWED_LAYERS:
            return False, f"Invalid layer '{layer}' (must be 'base' or 'shift')"
        if not isinstance(key, str) or key not in ALLOWED_KEYS:
            return False, f"Key '{key}' is not an allowed key"
        if not self.is_editable_key(key):
            return False, "This key is a vowel key. Change it in Vowel keys first."
        if key == _get_break_key(self._current):
            return False, "This key is the break key. Change it in Consonant sequences first."

        layer_dict = self._current.setdefault("layers", {}).setdefault(layer, {})
        layer_dict.pop(key, None)
        return True, f"Cleared assignment on {layer}.{key}"

    def reset_key(self, layer: str, key: str) -> tuple[bool, str]:
        """Reset a single key on a layer from the bundled default layout."""
        if layer not in ALLOWED_LAYERS:
            return False, f"Invalid layer '{layer}' (must be 'base' or 'shift')"
        if not isinstance(key, str) or key not in ALLOWED_KEYS:
            return False, f"Key '{key}' is not an allowed key"
        if not self.is_editable_key(key):
            return False, "This key is a vowel key. Change it in Vowel keys first."
        if key == _get_break_key(self._current):
            return False, "This key is the break key. Change it in Consonant sequences first."

        default_val = self._default.get("layers", {}).get(layer, {}).get(key)
        layer_dict = self._current.setdefault("layers", {}).setdefault(layer, {})
        if default_val is not None:
            if isinstance(default_val, list):
                layer_dict[key] = list(default_val[:7])
            else:
                layer_dict[key] = default_val
        else:
            layer_dict.pop(key, None)

        return True, f"Reset {layer}.{key} to default"

    def reset_all(self) -> tuple[bool, str]:
        """Reset all layer assignments and custom shortcuts back to bundled default values."""
        default_layers = self._default.get("layers", {})
        self._current["layers"] = {}
        for layer_name in ("base", "shift"):
            layer = default_layers.get(layer_name, {})
            copied_layer = {}
            for k, v in layer.items():
                if isinstance(v, list):
                    copied_layer[k] = list(v[:7])
                else:
                    copied_layer[k] = v
            self._current["layers"][layer_name] = copied_layer

        # Remove custom chords on reset all
        self._current.pop("chords", None)

        # Reset vowel keys and double_press / vowel_sequences
        if "vowels" in self._default:
            self._current["vowels"] = copy.deepcopy(self._default["vowels"])
        else:
            self._current.pop("vowels", None)
        if "double_press" in self._default:
            self._current["double_press"] = copy.deepcopy(self._default["double_press"])
        else:
            self._current.pop("double_press", None)
        if "vowel_sequences" in self._default:
            self._current["vowel_sequences"] = copy.deepcopy(self._default["vowel_sequences"])
        else:
            self._current.pop("vowel_sequences", None)
        if "standalone_vowels" in self._default:
            self._current["standalone_vowels"] = copy.deepcopy(self._default["standalone_vowels"])
        if "standalone_tables" in self._default:
            self._current["standalone_tables"] = copy.deepcopy(self._default["standalone_tables"])
        else:
            self._current.pop("standalone_tables", None)
        _reset_consonant_sequences(self._current, self._default)

        return True, "Reset all key assignments to default"

    def get_consonant_sequences(self) -> list[dict[str, Any]]:
        """Return current consonant sequences."""
        return _get_consonant_sequences(self._current)

    def add_consonant_sequence(
        self, keys: list[str], target_key: str, target_layer: str
    ) -> tuple[bool, str]:
        """Add a consonant sequence in memory."""
        return _add_consonant_sequence(self._current, keys, target_key, target_layer)

    def update_consonant_sequence(
        self, index: int, keys: list[str], target_key: str, target_layer: str
    ) -> tuple[bool, str]:
        """Update an existing consonant sequence in memory."""
        return _update_consonant_sequence(
            self._current, index, keys, target_key, target_layer
        )

    def remove_consonant_sequence(self, index: int) -> tuple[bool, str]:
        """Remove a consonant sequence in memory."""
        return _remove_consonant_sequence(self._current, index)

    def reset_consonant_sequences(self) -> tuple[bool, str]:
        """Reset consonant sequences and break key back to bundled default values."""
        return _reset_consonant_sequences(self._current, self._default)

    def get_break_key(self) -> str | None:
        """Return current break key evdev name or None."""
        return _get_break_key(self._current)

    def set_break_key(self, key: str | None) -> tuple[bool, str]:
        """Set or clear the break key in memory."""
        return _set_break_key(self._current, key)

    def get_family_keys_for_layer(self, layer: str) -> list[tuple[str, str]]:
        """Return [(evdev_key, first_form_char), ...] for keys with a family on layer."""
        return _get_family_keys_for_layer(self._current, layer)

    def get_vowel_sequences(self) -> dict[int, list[str]]:
        """Return current vowel sequences for forms 1, 2, 3, 4, 5, 7."""
        return _get_vowel_sequences(self._current)

    def get_form_for_vowel_key(self, key: str) -> int | None:
        """Return the first vowel form number for a key, or None."""
        return _get_form_for_vowel_key(self._current, key)

    def set_vowel_sequence(
        self, form: int, seq: list[str] | None, allow_swap: bool = False
    ) -> tuple[bool, str, int | None]:
        """Assign, unassign, or swap a vowel sequence in memory."""
        return _set_vowel_sequence(self._current, form, seq, allow_swap=allow_swap)

    def reset_vowel_keys(self) -> tuple[bool, str]:
        """Reset vowel sequences and standalone tables back to bundled default values."""
        ok, msg = _reset_vowel_keys(self._current, self._default)
        if "standalone_tables" in self._default:
            self._current["standalone_tables"] = copy.deepcopy(self._default["standalone_tables"])
        else:
            self._current.pop("standalone_tables", None)
        return ok, msg

    def get_standalone_table(self, layer: str) -> dict[str, Any] | None:
        """Return standalone vowel table for 'normal' or 'shift', or None."""
        return _get_standalone_table(self._current, layer)

    def add_standalone_table(self, layer: str) -> tuple[bool, str]:
        """Add the default standalone vowel table for 'normal' or 'shift'."""
        return _add_standalone_table(self._current, layer)

    def set_standalone_family(self, layer: str, family: list[str]) -> tuple[bool, str]:
        """Update the 7-character family for a standalone vowel table."""
        return _set_standalone_family(self._current, layer, family)

    def set_standalone_sequence(
        self, layer: str, form: int, seq: list[str] | None, allow_swap: bool = False
    ) -> tuple[bool, str, int | None]:
        """Assign, unassign, or swap a sequence in a standalone vowel table."""
        return _set_standalone_sequence(
            self._current, layer, form, seq, allow_swap=allow_swap
        )

    def get_vowel_example_consonant(self) -> tuple[str, list[str]] | None:
        """Return (typing_char, 7_forms) for live vowel examples."""
        return _get_vowel_example_consonant(self._current)

    def discard_changes(self) -> None:
        """Discard in-memory changes and revert to initial loaded state."""
        self._current = copy.deepcopy(self._initial)

    def duplicate_report(self) -> list[str]:
        """Report any families assigned to multiple keys as non-blocking warnings."""
        family_map: dict[str, list[str]] = {}
        for layer_name in ("base", "shift"):
            layer = self._current.get("layers", {}).get(layer_name, {})
            for key, val in layer.items():
                if isinstance(val, list) and len(val) >= 7:
                    # Identify family by first form
                    fam_char = val[0]
                    family_map.setdefault(fam_char, []).append(f"{layer_name}.{key}")

        warnings: list[str] = []
        for fam_char, key_list in sorted(family_map.items()):
            if len(key_list) > 1:
                warnings.append(
                    f"Family '{fam_char}' is assigned to multiple keys: {', '.join(key_list)}"
                )

        return warnings

    def to_layout_dict(self) -> dict[str, Any]:
        """Return a validated layout dictionary ready to save."""
        result = copy.deepcopy(self._current)
        result["schema_version"] = 2

        # Ensure all families have exactly 7 forms
        for layer_name in ("base", "shift"):
            layer = result.get("layers", {}).get(layer_name, {})
            if isinstance(layer, dict):
                for k, v in list(layer.items()):
                    if isinstance(v, list) and len(v) >= 7:
                        layer[k] = list(v[:7])

        # Migrate legacy vowels/double_press to vowel_sequences on save
        _migrate_vowel_tables_on_save(result)

        # Validate with validate_layout_v2
        val_res = validate_layout_v2(result)
        if not val_res.ok:
            raise ValueError(f"Invalid v2 layout produced: {'; '.join(val_res.errors)}")

        return result
