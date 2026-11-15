"""Keyboard layout visual view and row mapping functions for GeezKey."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
try:
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    HAS_ADW = True
except (ValueError, ImportError):
    HAS_ADW = False

from gi.repository import Gtk

from geezkey.core.config_manager import ConfigManager
from geezkey.core.validation import ALLOWED_KEYS

# Physical US QWERTY layout rows: (evdev_name or None, label)
KEYBOARD_LAYOUT_DEFINITION: list[list[tuple[str | None, str]]] = [
    [
        ("KEY_GRAVE", "`"),
        ("KEY_1", "1"),
        ("KEY_2", "2"),
        ("KEY_3", "3"),
        ("KEY_4", "4"),
        ("KEY_5", "5"),
        ("KEY_6", "6"),
        ("KEY_7", "7"),
        ("KEY_8", "8"),
        ("KEY_9", "9"),
        ("KEY_0", "0"),
        ("KEY_MINUS", "-"),
        ("KEY_EQUAL", "="),
        (None, "Backspace"),
    ],
    [
        (None, "Tab"),
        ("KEY_Q", "Q"),
        ("KEY_W", "W"),
        ("KEY_E", "E"),
        ("KEY_R", "R"),
        ("KEY_T", "T"),
        ("KEY_Y", "Y"),
        ("KEY_U", "U"),
        ("KEY_I", "I"),
        ("KEY_O", "O"),
        ("KEY_P", "P"),
        ("KEY_LEFTBRACE", "["),
        ("KEY_RIGHTBRACE", "]"),
        ("KEY_BACKSLASH", "\\"),
    ],
    [
        (None, "Caps"),
        ("KEY_A", "A"),
        ("KEY_S", "S"),
        ("KEY_D", "D"),
        ("KEY_F", "F"),
        ("KEY_G", "G"),
        ("KEY_H", "H"),
        ("KEY_J", "J"),
        ("KEY_K", "K"),
        ("KEY_L", "L"),
        ("KEY_SEMICOLON", ";"),
        ("KEY_APOSTROPHE", "'"),
        (None, "Enter"),
    ],
    [
        (None, "Shift"),
        ("KEY_Z", "Z"),
        ("KEY_X", "X"),
        ("KEY_C", "C"),
        ("KEY_V", "V"),
        ("KEY_B", "B"),
        ("KEY_N", "N"),
        ("KEY_M", "M"),
        ("KEY_COMMA", ","),
        ("KEY_DOT", "."),
        ("KEY_SLASH", "/"),
        (None, "Shift"),
    ],
    [
        (None, "Ctrl"),
        (None, "Super"),
        (None, "Alt"),
        ("KEY_SPACE", "Space"),
        (None, "Alt"),
        (None, "Super"),
        (None, "Ctrl"),
    ],
]


def build_keyboard_rows(layout: dict[str, Any] | None) -> list[list[dict[str, Any]]]:
    """Return QWERTY row structure with characters mapped from layout."""
    if not isinstance(layout, dict):
        layout = {}

    layers = layout.get("layers", {})
    if not isinstance(layers, dict):
        layers = {}

    base_layer = layers.get("base", {})
    if not isinstance(base_layer, dict):
        base_layer = {}

    shift_layer = layers.get("shift", {})
    if not isinstance(shift_layer, dict):
        shift_layer = {}

    rows: list[list[dict[str, Any]]] = []
    for def_row in KEYBOARD_LAYOUT_DEFINITION:
        row_keys: list[dict[str, Any]] = []
        for evdev_name, label in def_row:
            if evdev_name is not None and evdev_name in ALLOWED_KEYS:
                base_char = base_layer.get(evdev_name)
                shift_char = shift_layer.get(evdev_name)
                if isinstance(base_char, list) and len(base_char) > 0 and isinstance(base_char[0], str):
                    base_char = base_char[0]
                elif not isinstance(base_char, str):
                    base_char = None
                if isinstance(shift_char, list) and len(shift_char) > 0 and isinstance(shift_char[0], str):
                    shift_char = shift_char[0]
                elif not isinstance(shift_char, str):
                    shift_char = None
            else:
                base_char = None
                shift_char = None

            row_keys.append(
                {
                    "evdev_name": evdev_name,
                    "label": label,
                    "base_char": base_char,
                    "shift_char": shift_char,
                }
            )
        rows.append(row_keys)

    return rows


def get_active_layout_key(config_manager: ConfigManager) -> str:
    """Read the active layout key from config.json, defaulting to 'default'."""
    if config_manager.config_file.is_file():
        try:
            with open(config_manager.config_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict) and "current_layout" in data:
                    return str(data["current_layout"])
        except Exception:
            pass
    return "default"


class LayoutPage(Gtk.Box):
    """Visual on-screen keyboard showing active layout mappings."""

    def __init__(
        self,
        config_manager: ConfigManager,
        layout_data: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=16, **kwargs)
        self.set_margin_top(18)
        self.set_margin_bottom(18)
        self.set_margin_start(18)
        self.set_margin_end(18)

        self.config_manager = config_manager
        self.layout_data = layout_data

        self._build_ui()

    def reload_layout(self, layout_key: str | None = None) -> None:
        """Reload the layout data and refresh the visual preview."""
        if layout_key is None:
            layout_key = get_active_layout_key(self.config_manager)
        self.layout_data, _ = self.config_manager.load_layout(layout_key)
        child = self.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            self.remove(child)
            child = next_child
        self._build_ui()

    def _build_ui(self) -> None:
        if self.layout_data is None:
            self.config_manager.ensure_initialized()
            active_key = get_active_layout_key(self.config_manager)
            self.layout_data, _ = self.config_manager.load_layout(active_key)

        layout_name = self.layout_data.get("name", "Active Layout")
        layout_desc = self.layout_data.get(
            "description", "Visual keyboard character mapping preview"
        )

        # Header info
        header_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        header_box.set_halign(Gtk.Align.CENTER)

        title_label = Gtk.Label()
        title_label.set_markup(
            f"<span size='large' weight='bold'>{layout_name}</span>"
        )
        header_box.append(title_label)

        desc_label = Gtk.Label(label=layout_desc)
        desc_label.add_css_class("dim-label")
        header_box.append(desc_label)

        self.append(header_box)

        is_v2 = (
            isinstance(self.layout_data, dict)
            and self.layout_data.get("schema_version") == 2
        )
        if is_v2:
            if HAS_ADW and hasattr(Adw, "Banner"):
                banner = Adw.Banner(
                    title="This layout uses vowel mode. The editor for it arrives in a later version."
                )
                banner.set_revealed(True)
                self.append(banner)
            else:
                banner = Gtk.Label(
                    label="This layout uses vowel mode. The editor for it arrives in a later version."
                )
                banner.add_css_class("accent")
                self.append(banner)

        # Scrolled container for keyboard
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_hexpand(True)
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)

        kb_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        kb_box.set_halign(Gtk.Align.CENTER)
        kb_box.set_valign(Gtk.Align.CENTER)
        kb_box.set_margin_top(12)
        kb_box.set_margin_bottom(12)

        rows = build_keyboard_rows(self.layout_data)
        for row in rows:
            row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            row_box.set_halign(Gtk.Align.CENTER)

            for key in row:
                btn = self._create_key_widget(key)
                row_box.append(btn)

            kb_box.append(row_box)

        scrolled.set_child(kb_box)
        self.append(scrolled)

    def _create_key_widget(self, key: dict[str, Any]) -> Gtk.Widget:
        label = key["label"]
        base_char = key["base_char"]

        btn = Gtk.Button()
        btn.set_sensitive(False)
        btn.set_can_focus(False)

        # Sizing per key type
        if label == "Space":
            btn.set_size_request(240, 52)
        elif label in ("Backspace", "Enter", "Shift"):
            btn.set_size_request(76, 52)
        elif label in ("Tab", "Caps"):
            btn.set_size_request(64, 52)
        elif label in ("Ctrl", "Alt", "Super"):
            btn.set_size_request(52, 52)
        else:
            btn.set_size_request(46, 52)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        content.set_valign(Gtk.Align.CENTER)
        content.set_halign(Gtk.Align.CENTER)

        # Latin label
        lbl_latin = Gtk.Label()
        lbl_latin.set_markup(f"<span size='x-small' alpha='65%'>{label}</span>")
        content.append(lbl_latin)

        # Amharic character
        lbl_amharic = Gtk.Label()
        if base_char:
            lbl_amharic.set_markup(
                f"<span size='large' weight='bold'>{base_char}</span>"
            )
        else:
            lbl_amharic.set_text(" ")
        content.append(lbl_amharic)

        btn.set_child(content)
        return btn
