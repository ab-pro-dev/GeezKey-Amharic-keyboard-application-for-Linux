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

from gi.repository import GLib, Gtk

from geezkey.app.vowel_guide import VowelGuide, get_quick_guide_data
from geezkey.core.config_manager import ConfigManager
from geezkey.core.validation import ALLOWED_KEYS
from geezkey.core.vowels import get_all_vowel_keys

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
        super().__init__(orientation=Gtk.Orientation.VERTICAL, **kwargs)
        self.config_manager = config_manager
        self.layout_data = layout_data
        self._current_unit_width: int = 46
        self._key_buttons: list[tuple[Gtk.Button, float]] = []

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
        self._key_buttons.clear()
        self._build_ui()

    def set_available_width(self, width: int) -> None:
        """Scale keyboard keys according to available window width."""
        avail = min(width - 96, 864) if width > 96 else max(240, width - 32)
        unit = max(28, min(50, int((avail - 56) / 15.2)))
        if unit != self._current_unit_width:
            self._current_unit_width = unit
            key_height = max(32, min(52, int(unit * 0.95)))
            for btn, mult in self._key_buttons:
                btn.set_size_request(int(unit * mult), key_height)

    def _build_ui(self) -> None:
        if self.layout_data is None:
            self.config_manager.ensure_initialized()
            active_key = get_active_layout_key(self.config_manager)
            self.layout_data, _ = self.config_manager.load_layout(active_key)

        self.is_v2 = (
            isinstance(self.layout_data, dict)
            and self.layout_data.get("schema_version") == 2
        )
        if not self.is_v2:
            lbl = Gtk.Label(
                label="This layout uses the old style and is no longer supported. Open Home and choose a vowel layout."
            )
            lbl.set_halign(Gtk.Align.CENTER)
            lbl.set_valign(Gtk.Align.CENTER)
            lbl.set_vexpand(True)
            lbl.set_hexpand(True)
            self.append(lbl)
            return

        layout_name = self.layout_data.get("name", "Active Layout")
        layout_desc = self.layout_data.get(
            "description", "Visual keyboard character mapping preview"
        )

        # Outer vertical ScrolledWindow (never horizontal)
        page_scroller = Gtk.ScrolledWindow()
        page_scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        page_scroller.set_vexpand(True)
        page_scroller.set_hexpand(True)

        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)

        # Header info
        header_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        header_box.set_halign(Gtk.Align.CENTER)
        header_box.set_margin_top(12)

        title_label = Gtk.Label()
        title_label.set_markup(
            f"<span size='large' weight='bold'>{GLib.markup_escape_text(layout_name)}</span>"
        )
        header_box.append(title_label)

        desc_label = Gtk.Label(label=layout_desc)
        desc_label.add_css_class("dim-label")
        desc_label.set_wrap(True)
        header_box.append(desc_label)

        content_box.append(header_box)

        # Keyboard chart inside its own horizontal ScrolledWindow
        self.chart_scroller = Gtk.ScrolledWindow()
        self.chart_scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        self.chart_scroller.set_propagate_natural_width(False)
        self.chart_scroller.set_propagate_natural_height(True)
        self.chart_scroller.set_hexpand(True)

        self.kb_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.kb_box.set_halign(Gtk.Align.CENTER)
        self.kb_box.set_valign(Gtk.Align.CENTER)
        self.kb_box.set_margin_top(8)
        self.kb_box.set_margin_bottom(12)

        self.guide = VowelGuide()
        self.guide.set_visible(False)
        self._selected = None
        self._families = {}
        rows = build_keyboard_rows(self.layout_data)
        for row in rows:
            row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            row_box.set_halign(Gtk.Align.CENTER)

            for key in row:
                btn = self._create_key_widget(key)
                row_box.append(btn)

            self.kb_box.append(row_box)

        self.chart_scroller.set_child(self.kb_box)
        content_box.append(self.chart_scroller)
        if self._families:
            content_box.append(Gtk.Label(
                label="Select a consonant to see its vowel combinations.", wrap=True
            ))
            content_box.append(self.guide)
            initial = self._families.get("h") or next(iter(self._families.values()))
            initial.emit("clicked")

        if HAS_ADW:
            clamp = Adw.Clamp()
            clamp.set_maximum_size(960)
            clamp.set_tightening_threshold(640)
            clamp.set_margin_start(12)
            clamp.set_margin_end(12)
            clamp.set_child(content_box)
            page_scroller.set_child(clamp)
        else:
            content_box.set_margin_start(12)
            content_box.set_margin_end(12)
            page_scroller.set_child(content_box)

        self.append(page_scroller)

    def _show_family(self, button: Gtk.Button, items: list[tuple[str, str]]) -> None:
        if self._selected:
            self._selected.remove_css_class("key-selected")
        button.add_css_class("key-selected")
        self._selected = button
        self.guide.display(items)

    def _create_key_widget(self, key: dict[str, Any]) -> Gtk.Widget:
        evdev_name = key.get("evdev_name")
        label = key["label"]
        base_char = key["base_char"]

        btn = Gtk.Button()
        btn.add_css_class("keyboard-key")
        letter = label.lower()
        items = get_quick_guide_data(self.layout_data, letter) if len(letter) == 1 else None
        if items:
            self._families[letter] = btn
            btn.connect("clicked", self._show_family, items)
        else:
            btn.set_can_target(False)
            btn.set_focusable(False)

        vowels = get_all_vowel_keys(self.layout_data) if isinstance(self.layout_data, dict) else set()
        if evdev_name and evdev_name in ALLOWED_KEYS:
            if evdev_name in vowels:
                btn.add_css_class("key-fixed")
            elif base_char:
                btn.add_css_class("key-assigned")
            else:
                btn.add_css_class("key-empty")
        else:
            btn.add_css_class("key-modifier")

        # Multiplier per key type
        mult = 1.0
        if label == "Space":
            mult = 5.0
        elif label in ("Backspace", "Enter", "Shift"):
            mult = 1.8
        elif label in ("Tab", "Caps"):
            mult = 1.4
        elif label in ("Ctrl", "Alt", "Super"):
            mult = 1.2
        else:
            mult = 1.0

        self._key_buttons.append((btn, mult))
        key_h = max(32, min(52, int(self._current_unit_width * 0.95)))
        btn.set_size_request(int(self._current_unit_width * mult), key_h)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        content.set_valign(Gtk.Align.CENTER)
        content.set_halign(Gtk.Align.CENTER)

        # Latin label
        lbl_latin = Gtk.Label()
        lbl_latin.add_css_class("key-latin-label")
        lbl_latin.set_text(label)
        content.append(lbl_latin)

        # Amharic character
        lbl_amharic = Gtk.Label()
        lbl_amharic.add_css_class("ethiopic")
        if base_char:
            lbl_amharic.set_text(base_char)
        else:
            lbl_amharic.set_text(" ")
        lbl_amharic.set_visible(bool(base_char))
        content.append(lbl_amharic)

        btn.set_child(content)
        return btn
