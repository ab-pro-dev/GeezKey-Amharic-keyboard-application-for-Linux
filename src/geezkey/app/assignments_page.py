"""Key assignments page and layout edit session for GeezKey."""

from __future__ import annotations

import copy
import json
import logging
from pathlib import Path
from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
try:
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    HAS_ADW = True
except (ValueError, ImportError):
    HAS_ADW = False

from gi.repository import Gdk, GLib, Gtk

from geezkey.app.layout_page import KEYBOARD_LAYOUT_DEFINITION, build_keyboard_rows
from geezkey.app.letter_picker_dialog import (
    DirectEntryPickerDialog,
    FamilyPickerDialog,
    SingleLetterPickerDialog,
)
from geezkey.core.config_manager import ConfigManager
from geezkey.core.standalone_tables import STANDALONE_FORMS
from geezkey.core.v2_editor import (
    KEY_LABEL_MAP,
    V2LayoutEditSession,
    decide_panel_state,
    decide_reset_status_message,
)
from geezkey.core.validation import ALLOWED_KEYS, ALLOWED_LAYERS, validate_layout
from geezkey.core.vowels import (
    ASSIGNABLE_VOWEL_KEYS,
    EDITABLE_VOWEL_FORMS,
    NONE_SENTINEL,
    get_vowel_sequences,
    key_to_short_label,
    key_to_typing_char,
)

logger = logging.getLogger(__name__)

# Constants for key label minimum font sizes (in pixels)
MIN_LABEL_SIZE_MODIFIER_PX: int = 11
MIN_LABEL_SIZE_CORNER_PX: int = 10
MIN_LABEL_SIZE_VOWEL_PX: int = 11

MODIFIER_KEY_LABELS: set[str] = {
    "Tab",
    "Caps",
    "Shift",
    "Ctrl",
    "Super",
    "Alt",
    "Enter",
    "Backspace",
    "Space",
}


def calc_label_font_size(label_type: str, unit_width: int) -> int:
    """Calculate key label font size in pixels.

    Scales up with unit_width (28..56 px), never dropping below minimums:
      - modifier: 11 px
      - corner: 10 px
      - vowel: 11 px
    """
    scale = max(1.0, unit_width / 32.0)
    if label_type == "modifier":
        return max(MIN_LABEL_SIZE_MODIFIER_PX, int(round(MIN_LABEL_SIZE_MODIFIER_PX * scale)))
    elif label_type == "vowel":
        return max(MIN_LABEL_SIZE_VOWEL_PX, int(round(MIN_LABEL_SIZE_VOWEL_PX * scale)))
    elif label_type == "corner":
        return max(MIN_LABEL_SIZE_CORNER_PX, int(round(MIN_LABEL_SIZE_CORNER_PX * scale)))
    return 10


class LayoutEditSession:
    """In-memory layout editing session with stage-then-save semantics for v1 layouts."""

    def __init__(self, initial_layout: dict[str, Any]) -> None:
        self._original = copy.deepcopy(initial_layout)
        self._current = copy.deepcopy(initial_layout)

    def set_assignment(
        self, key: str, layer: str, char: str | None
    ) -> list[str]:
        """Set or clear a key assignment on the specified layer.

        Returns a list of validation error strings if invalid without applying change.
        """
        if not isinstance(key, str) or key not in ALLOWED_KEYS:
            return [f"Key '{key}' is not an allowed evdev key"]
        if layer not in ALLOWED_LAYERS:
            return [f"Layer '{layer}' must be 'base' or 'shift'"]
        if self._current.get("schema_version") == 2:
            return ["Editing vowel-mode layout (schema_version 2) is not supported in this session."]

        candidate = copy.deepcopy(self._current)
        layers = candidate.setdefault("layers", {})
        if not isinstance(layers, dict):
            candidate["layers"] = {}
            layers = candidate["layers"]

        target_layer = layers.setdefault(layer, {})
        if not isinstance(target_layer, dict):
            layers[layer] = {}
            target_layer = layers[layer]

        if char is None or char == "":
            target_layer.pop(key, None)
            self._current = candidate
            return []

        target_layer[key] = char
        res = validate_layout(candidate)
        if not res.ok:
            return res.errors

        self._current = candidate
        return []

    def has_unsaved_changes(self) -> bool:
        """Return True if working copy differs from original loaded copy."""
        return self._current != self._original

    def get_current(self) -> dict[str, Any]:
        """Return a deep copy of the current in-memory working layout."""
        return copy.deepcopy(self._current)

    def discard_changes(self) -> None:
        """Revert in-memory working copy back to the original layout."""
        self._current = copy.deepcopy(self._original)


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


def get_v2_key_shortcuts(
    layout_data: dict[str, Any] | None, evdev_name: str, key_label: str
) -> list[str]:
    """Return the 7 typing shortcut strings for the given evdev key.

    e.g. for KEY_B ('B'): ['b+a', 'b+u', 'b+i', 'b+a+a', 'b+e', 'b', 'b+o']
    """
    c_key = (
        key_label.lower()
        if key_label
        else (evdev_name[4:].lower() if evdev_name.startswith("KEY_") else evdev_name.lower())
    )
    if not isinstance(layout_data, dict):
        return [
            f"{c_key}+a",
            f"{c_key}+u",
            f"{c_key}+i",
            f"{c_key}+a+a",
            f"{c_key}+e",
            f"{c_key}",
            f"{c_key}+o",
        ]

    seqs = get_vowel_sequences(layout_data)
    shortcuts: list[str] = []
    for form_num in (1, 2, 3, 4, 5, 6, 7):
        if form_num == 6:
            shortcuts.append(c_key)
        elif form_num in seqs:
            parts = [c_key] + [key_to_typing_char(k) for k in seqs[form_num]]
            shortcuts.append("+".join(parts))
        else:
            shortcuts.append("—")
    return shortcuts


class AssignmentsPage(Gtk.Box):
    """Key assignments page with visual clickable keyboard and in-memory editing."""

    def __init__(
        self,
        config_manager: ConfigManager,
        layout_key: str | None = None,
        **kwargs: Any,
    ) -> None:
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0, **kwargs)
        self.set_margin_top(8)
        self.set_margin_bottom(8)
        self.set_margin_start(12)
        self.set_margin_end(12)

        self.config_manager = config_manager
        self.config_manager.ensure_initialized()
        self.layout_key = layout_key or get_active_layout_key(config_manager)

        self._current_layer = "base"
        self._v2_selected_key: str | None = None
        self._selected_key_data: dict[str, Any] | None = None
        self._key_button_map: dict[str, tuple[Gtk.Button, Gtk.Label, Gtk.Label]] = {}
        self._current_unit_width: int = 38
        self._key_buttons: list[tuple[Gtk.Button, float]] = []
        self._modifier_labels: list[tuple[str, Gtk.Label]] = []

        self.connect("map", self._on_map)
        self._load_session_and_build()

    def _on_map(self, *_: Any) -> None:
        root = self.get_root()
        if root and hasattr(root, "get_width"):
            w = root.get_width()
            if w > 0:
                self.set_available_width(w)

    def set_available_width(self, width: int) -> None:
        """Scale keyboard keys according to available window width."""
        avail = min(width - 96, 864) if width > 96 else max(240, width - 32)
        unit = max(28, min(50, int((avail - 56) / 15.2)))
        if unit != self._current_unit_width:
            self._current_unit_width = unit
            key_h = max(32, min(52, int(unit * 0.95)))
            for btn, mult in self._key_buttons:
                btn.set_size_request(int(unit * mult), key_h)
            self._v2_scale_key_labels()

    def set_narrow_mode(self, is_narrow: bool) -> None:
        """Switch between horizontal and stacked vertical layout for header buttons."""
        if hasattr(self, "header_box") and hasattr(self, "btn_flow"):
            if is_narrow:
                self.header_box.set_orientation(Gtk.Orientation.VERTICAL)
                self.btn_flow.set_halign(Gtk.Align.START)
            else:
                self.header_box.set_orientation(Gtk.Orientation.HORIZONTAL)
                self.btn_flow.set_halign(Gtk.Align.END)

    def _load_session_and_build(self) -> None:
        layout_data, _ = self.config_manager.load_layout(self.layout_key)
        self.is_v2 = (
            isinstance(layout_data, dict)
            and layout_data.get("schema_version") == 2
        )

        if self.is_v2:
            self.v2_session = V2LayoutEditSession(layout_data)

        self._build_ui()

    def reload_layout(self, layout_key: str | None = None) -> None:
        """Reload the key assignment session for the active layout."""
        if layout_key is None:
            layout_key = get_active_layout_key(self.config_manager)

        if self.has_unsaved_changes():
            win = self.get_root() if hasattr(self, "get_root") else None
            if isinstance(win, Gtk.Window):
                self.prompt_unsaved_changes(
                    win, lambda: self._do_reload_layout(layout_key)
                )
                return

        self._do_reload_layout(layout_key)

    def _do_reload_layout(self, layout_key: str) -> None:
        self.layout_key = layout_key
        self._v2_selected_key = None
        self._selected_key_data = None
        self._key_button_map.clear()
        child = self.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            self.remove(child)
            child = next_child
        self._load_session_and_build()

    def has_unsaved_changes(self) -> bool:
        """Check whether the edit session has unsaved modifications."""
        if getattr(self, "is_v2", False) and hasattr(self, "v2_session") and self.v2_session:
            return self.v2_session.is_dirty
        return False

    def discard_changes(self) -> None:
        """Discard in-memory changes and refresh view."""
        if getattr(self, "is_v2", False) and hasattr(self, "v2_session") and self.v2_session:
            self.v2_session.discard_changes()
            self._v2_refresh_all()
            self._show_banner("Changes discarded.", is_error=False)

    def _build_ui(self) -> None:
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

        if not HAS_ADW:
            fallback_label = Gtk.Label(label="This editor needs libadwaita")
            fallback_label.set_halign(Gtk.Align.CENTER)
            fallback_label.set_valign(Gtk.Align.CENTER)
            fallback_label.set_vexpand(True)
            fallback_label.set_hexpand(True)
            self.append(fallback_label)
            return

        self._build_v2_ui()

    # =========================================================================
    # V2 UI Implementation (Libadwaita)
    # =========================================================================

    def _set_action_btn_visible(self, btn: Gtk.Widget, visible: bool) -> None:
        btn.set_visible(visible)
        p = btn.get_parent()
        if p and isinstance(p, Gtk.FlowBoxChild):
            p.set_visible(visible)

    def _build_v2_ui(self) -> None:
        layout_dict = self.v2_session.to_layout_dict()
        layout_name = layout_dict.get("name", self.layout_key)

        # ScrolledWindow fallback for small displays
        self.v2_scrolled = Gtk.ScrolledWindow()
        self.v2_scrolled.set_vexpand(True)
        self.v2_scrolled.set_hexpand(True)
        self.v2_scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.v2_scrolled.set_min_content_width(320)

        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        content_box.set_margin_top(4)
        content_box.set_margin_bottom(4)
        content_box.set_margin_start(4)
        content_box.set_margin_end(4)

        # 1. Action header
        self.header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)

        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title_box.set_hexpand(True)

        title_label = Gtk.Label(label="Key Assignments", halign=Gtk.Align.START)
        title_label.add_css_class("title-2")
        title_box.append(title_label)

        sub_label = Gtk.Label(
            label=f"Layout: {layout_name} · Vowel mode",
            halign=Gtk.Align.START,
        )
        sub_label.add_css_class("dim-label")
        sub_label.set_wrap(True)
        title_box.append(sub_label)

        self.header_box.append(title_box)

        self.btn_flow = Gtk.FlowBox()
        self.btn_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        self.btn_flow.set_max_children_per_line(4)
        self.btn_flow.set_min_children_per_line(1)
        self.btn_flow.set_column_spacing(6)
        self.btn_flow.set_row_spacing(6)
        self.btn_flow.set_halign(Gtk.Align.END)
        self.btn_flow.set_valign(Gtk.Align.CENTER)

        # Unsaved changes indicator
        self.unsaved_indicator = Gtk.Label(label="● Unsaved changes")
        self.unsaved_indicator.add_css_class("unsaved-indicator")
        self.unsaved_indicator.set_visible(self.v2_session.is_dirty)
        self.btn_flow.append(self.unsaved_indicator)

        # Discard button (sensitive only when session is dirty)
        self.btn_discard = Gtk.Button(label="Discard changes")
        self.btn_discard.set_sensitive(self.v2_session.is_dirty)
        self.btn_discard.connect("clicked", lambda _: self.discard_changes())
        self.btn_flow.append(self.btn_discard)

        # Save button (sensitive only when session is dirty)
        self.btn_save = Gtk.Button(label="Save")
        self.btn_save.add_css_class("suggested-action")
        self.btn_save.set_tooltip_text("Save changes (Ctrl+S)")
        self.btn_save.set_sensitive(self.v2_session.is_dirty)
        self.btn_save.connect("clicked", lambda _: self._on_v2_save_clicked())
        self.btn_flow.append(self.btn_save)

        # "..." menu button with "Reset all to default"
        popover = Gtk.Popover()
        pop_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        pop_box.set_margin_top(6)
        pop_box.set_margin_bottom(6)
        pop_box.set_margin_start(6)
        pop_box.set_margin_end(6)
        self.btn_reset_all = Gtk.Button(label="Reset all to default")
        self.btn_reset_all.add_css_class("flat")

        def _on_reset_menu_clicked(_: Any) -> None:
            popover.popdown()
            self._on_v2_reset_all_clicked()

        self.btn_reset_all.connect("clicked", _on_reset_menu_clicked)
        pop_box.append(self.btn_reset_all)
        popover.set_child(pop_box)

        self.btn_menu = Gtk.MenuButton()
        self.btn_menu.set_icon_name("view-more-symbolic")
        self.btn_menu.set_tooltip_text("More actions")
        self.btn_menu.set_popover(popover)
        self.btn_flow.append(self.btn_menu)

        self.header_box.append(self.btn_flow)
        content_box.append(self.header_box)

        # 2. Duplicate warning banner
        self.dup_warning_banner = Gtk.Label(visible=False, halign=Gtk.Align.START)
        self.dup_warning_banner.add_css_class("warning")
        self.dup_warning_banner.set_wrap(True)
        content_box.append(self.dup_warning_banner)

        # 3. Status / feedback banner
        self.status_banner = Gtk.Label(visible=False, halign=Gtk.Align.START)
        self.status_banner.set_wrap(True)
        content_box.append(self.status_banner)

        # 4. Layer switcher (Normal / Shift)
        layer_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        layer_box.set_halign(Gtk.Align.CENTER)

        layer_lbl = Gtk.Label(label="Layer:")
        layer_lbl.add_css_class("heading")
        layer_box.append(layer_lbl)

        toggle_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        toggle_box.add_css_class("linked")

        self.btn_layer_normal = Gtk.ToggleButton(
            label="Normal", active=(self._current_layer == "base")
        )
        self.btn_layer_shift = Gtk.ToggleButton(
            label="Shift",
            group=self.btn_layer_normal,
            active=(self._current_layer == "shift"),
        )

        def on_layer_toggled(_btn: Gtk.ToggleButton) -> None:
            if not _btn.get_active():
                return
            self._current_layer = "shift" if _btn == self.btn_layer_shift else "base"
            self._v2_refresh_keyboard_view()
            if self._v2_selected_key:
                self._v2_populate_edit_panel(self._v2_selected_key)

        self.btn_layer_normal.connect("toggled", on_layer_toggled)
        self.btn_layer_shift.connect("toggled", on_layer_toggled)
        toggle_box.append(self.btn_layer_normal)
        toggle_box.append(self.btn_layer_shift)
        layer_box.append(toggle_box)
        content_box.append(layer_box)

        # One-line legend under Layer switcher
        legend_box = Gtk.FlowBox()
        legend_box.set_selection_mode(Gtk.SelectionMode.NONE)
        legend_box.set_max_children_per_line(4)
        legend_box.set_min_children_per_line(1)
        legend_box.set_column_spacing(12)
        legend_box.set_row_spacing(4)
        legend_box.set_halign(Gtk.Align.CENTER)
        legend_box.set_margin_top(4)
        legend_box.set_margin_bottom(2)
        legend_box.add_css_class("key-legend")

        def make_legend_item(css_class: str, label_text: str) -> Gtk.Box:
            item = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            item.set_valign(Gtk.Align.CENTER)
            swatch = Gtk.Box()
            swatch.add_css_class("keyboard-key")
            swatch.add_css_class("legend-swatch")
            swatch.add_css_class(css_class)
            swatch.set_size_request(16, 16)
            item.append(swatch)
            lbl = Gtk.Label(label=label_text)
            item.append(lbl)
            return item

        legend_box.append(make_legend_item("key-assigned", "Assigned"))
        legend_box.append(make_legend_item("key-empty", "Empty"))
        legend_box.append(make_legend_item("key-fixed", "Vowel key"))
        legend_box.append(make_legend_item("key-modifier", "Not assignable"))
        content_box.append(legend_box)

        # 6. Visual keyboard inside horizontal scroll container
        self.chart_scroller = Gtk.ScrolledWindow()
        self.chart_scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        self.chart_scroller.set_propagate_natural_width(False)
        self.chart_scroller.set_propagate_natural_height(True)
        self.chart_scroller.set_min_content_width(200)
        self.chart_scroller.set_hexpand(True)

        self.kb_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.kb_box.set_halign(Gtk.Align.CENTER)
        self.kb_box.set_valign(Gtk.Align.CENTER)
        self.kb_box.set_margin_top(2)
        self.kb_box.set_margin_bottom(2)

        self._v2_render_keyboard_keys()
        self.chart_scroller.set_child(self.kb_box)
        content_box.append(self.chart_scroller)

        # 7. Edit panel (pinned directly under keyboard in a fixed-height area)
        self.v2_edit_panel = self._build_v2_edit_panel()
        content_box.append(self.v2_edit_panel)

        # 8. Vowel keys card under the chart
        self.vowel_keys_card = self._build_vowel_keys_card()
        content_box.append(self.vowel_keys_card)

        # 9. Consonant sequences card under Vowel keys
        self.consonant_sequences_card = self._build_consonant_sequences_card()
        content_box.append(self.consonant_sequences_card)

        # Bottom padding so last card has room above the sticky save bar
        content_box.set_margin_bottom(56)

        if HAS_ADW:
            clamp = Adw.Clamp()
            clamp.set_maximum_size(960)
            clamp.set_tightening_threshold(640)
            clamp.set_margin_start(12)
            clamp.set_margin_end(12)
            clamp.set_child(content_box)
            self.v2_scrolled.set_child(clamp)
        else:
            content_box.set_margin_start(12)
            content_box.set_margin_end(12)
            self.v2_scrolled.set_child(content_box)

        self.append(self.v2_scrolled)

        # Sticky bottom save bar (slides in only when dirty)
        self.save_bar_revealer = self._build_save_bar()
        self.append(self.save_bar_revealer)

        # Ctrl+S shortcut when focus is inside the page
        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        key_ctrl.connect("key-pressed", self._on_page_key_pressed)
        self.add_controller(key_ctrl)

        self._v2_update_duplicates()
        self._v2_update_button_states()

    def _build_v2_edit_panel(self) -> Gtk.Widget:
        panel_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        panel_box.set_margin_top(4)

        # 1. Placeholder state (no key selected)
        self.v2_placeholder = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.v2_placeholder.add_css_class("editor-card")
        self.v2_placeholder.set_valign(Gtk.Align.START)
        self.v2_placeholder.set_halign(Gtk.Align.FILL)

        ph_icon = Gtk.Image.new_from_icon_name("accessories-character-map-symbolic")
        ph_icon.set_pixel_size(28)
        ph_icon.add_css_class("dim-label")
        self.v2_placeholder.append(ph_icon)

        ph_lbl = Gtk.Label(
            label="Pick a key above to give it an Ethiopic letter or family.",
            halign=Gtk.Align.CENTER,
        )
        ph_lbl.add_css_class("dim-label")
        ph_lbl.set_wrap(True)
        self.v2_placeholder.append(ph_lbl)
        panel_box.append(self.v2_placeholder)

        # 2. Editable key editor state
        self.v2_editor_container = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=10, visible=False
        )
        self.v2_editor_container.add_css_class("editor-card")

        editor_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.v2_key_title = Gtk.Label(label="Key", halign=Gtk.Align.START)
        self.v2_key_title.add_css_class("title-3")
        editor_header.append(self.v2_key_title)

        self.v2_layer_badge = Gtk.Label(label="Normal layer")
        self.v2_layer_badge.add_css_class("layer-badge")
        editor_header.append(self.v2_layer_badge)
        self.v2_editor_container.append(editor_header)

        # Subtitle box
        self.v2_subtitle_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.v2_subtitle_prefix = Gtk.Label(label="Family: ", halign=Gtk.Align.START)
        self.v2_subtitle_prefix.add_css_class("dim-label")
        self.v2_subtitle_char = Gtk.Label(label="", halign=Gtk.Align.START)
        self.v2_subtitle_char.add_css_class("ethiopic")
        self.v2_subtitle_box.append(self.v2_subtitle_prefix)
        self.v2_subtitle_box.append(self.v2_subtitle_char)
        self.v2_editor_container.append(self.v2_subtitle_box)

        # Family 7 forms row
        self.v2_forms_box = Gtk.FlowBox()
        self.v2_forms_box.set_selection_mode(Gtk.SelectionMode.NONE)
        self.v2_forms_box.set_max_children_per_line(7)
        self.v2_forms_box.set_min_children_per_line(1)
        self.v2_forms_box.set_column_spacing(8)
        self.v2_forms_box.set_row_spacing(8)
        self.v2_forms_box.set_halign(Gtk.Align.START)
        self.v2_editor_container.append(self.v2_forms_box)

        # Direct character display
        self.v2_direct_lbl = Gtk.Label(label="", halign=Gtk.Align.START, visible=False)
        self.v2_direct_lbl.add_css_class("title-3")
        self.v2_direct_lbl.add_css_class("ethiopic")
        self.v2_direct_lbl.set_wrap(True)
        self.v2_editor_container.append(self.v2_direct_lbl)

        # Action buttons row
        self.v2_actions_box = Gtk.FlowBox()
        self.v2_actions_box.set_selection_mode(Gtk.SelectionMode.NONE)
        self.v2_actions_box.set_max_children_per_line(4)
        self.v2_actions_box.set_min_children_per_line(1)
        self.v2_actions_box.set_column_spacing(8)
        self.v2_actions_box.set_row_spacing(8)
        self.v2_actions_box.set_halign(Gtk.Align.START)

        # "Replace whole family..." button (indigo)
        self.btn_replace_family = Gtk.Button(label="Replace whole family...")
        self.btn_replace_family.add_css_class("suggested-action")
        self.btn_replace_family.connect("clicked", lambda _: self._on_v2_open_family_picker())
        self.v2_actions_box.append(self.btn_replace_family)

        # "Change" button for direct character
        self.btn_change_direct = Gtk.Button(label="Change")
        self.btn_change_direct.connect("clicked", lambda _: self._on_v2_open_direct_picker())
        self.v2_actions_box.append(self.btn_change_direct)

        # "Clear key" button (red text)
        self.btn_clear_key = Gtk.Button(label="Clear key")
        self.btn_clear_key.add_css_class("destructive-text")
        self.btn_clear_key.connect("clicked", lambda _: self._on_v2_clear_key_clicked())
        self.v2_actions_box.append(self.btn_clear_key)

        # "Reset key to default" button (plain)
        self.btn_reset_key = Gtk.Button(label="Reset key to default")
        self.btn_reset_key.connect("clicked", lambda _: self._on_v2_reset_key_clicked())
        self.v2_actions_box.append(self.btn_reset_key)

        self.v2_editor_container.append(self.v2_actions_box)

        # Muted line: "Changes are saved when you press Save."
        save_hint = Gtk.Label(
            label="Changes are saved when you press Save.",
            halign=Gtk.Align.START,
        )
        save_hint.add_css_class("dim-label")
        save_hint.set_wrap(True)
        self.v2_editor_container.append(save_hint)

        panel_box.append(self.v2_editor_container)
        return panel_box

    def _v2_render_keyboard_keys(self) -> None:
        while child := self.kb_box.get_first_child():
            self.kb_box.remove(child)

        self._key_buttons.clear()
        self._key_button_map.clear()
        self._modifier_labels.clear()
        for def_row in KEYBOARD_LAYOUT_DEFINITION:
            row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            row_box.set_halign(Gtk.Align.CENTER)

            for evdev_name, label in def_row:
                btn, lbl_latin, lbl_amharic = self._create_v2_key_widget(evdev_name, label)
                if evdev_name:
                    self._key_button_map[evdev_name] = (btn, lbl_latin, lbl_amharic)
                row_box.append(btn)

            self.kb_box.append(row_box)

    def _create_v2_key_widget(
        self, evdev_name: str | None, label: str
    ) -> tuple[Gtk.Button, Gtk.Label, Gtk.Label]:
        btn = Gtk.Button()
        btn.add_css_class("keyboard-key")
        btn.set_can_focus(False)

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

        key_h = max(32, min(52, int(self._current_unit_width * 0.95)))
        btn.set_size_request(int(self._current_unit_width * mult), key_h)
        self._key_buttons.append((btn, mult))

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        content.set_valign(Gtk.Align.CENTER)
        content.set_halign(Gtk.Align.CENTER)

        # Determine label type
        is_modifier = (label in MODIFIER_KEY_LABELS) or (not evdev_name) or (evdev_name not in ALLOWED_KEYS)
        label_type = "modifier" if is_modifier else "corner"
        font_sz = calc_label_font_size(label_type, self._current_unit_width)

        lbl_latin = Gtk.Label()
        lbl_latin.add_css_class("key-latin-label")
        lbl_latin._raw_label = label
        lbl_latin._label_type = label_type
        lbl_latin._font_size_px = font_sz
        lbl_latin.set_markup(f"<span size='{int(font_sz * 1024 * 72 / 96)}'>{label}</span>")
        if is_modifier:
            lbl_latin.set_halign(Gtk.Align.CENTER)
            lbl_latin.set_valign(Gtk.Align.CENTER)
        else:
            lbl_latin.set_halign(Gtk.Align.START)
        content.append(lbl_latin)

        # Bottom container for fixed vowel tag (with lock icon) or Ethiopic letter
        bottom_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        bottom_box.set_halign(Gtk.Align.CENTER)
        bottom_box.set_valign(Gtk.Align.CENTER)

        lock_img = Gtk.Image.new_from_icon_name("changes-prevent-symbolic")
        lock_img.add_css_class("key-lock-icon")
        lock_img.set_pixel_size(10)
        lock_img.set_visible(False)
        bottom_box.append(lock_img)

        lbl_amharic = Gtk.Label()
        bottom_box.append(lbl_amharic)
        content.append(bottom_box)

        lbl_amharic._lock_img = lock_img
        lbl_amharic._bottom_box = bottom_box

        disp = Gdk.Display.get_default()
        theme = Gtk.IconTheme.get_for_display(disp) if disp else None
        has_lock_icon = bool(theme and theme.has_icon("changes-prevent-symbolic"))

        if not evdev_name or evdev_name not in ALLOWED_KEYS:
            btn.add_css_class("key-modifier")
            btn.set_sensitive(False)
            btn.set_tooltip_text(label)
            bottom_box.set_visible(False)
            self._modifier_labels.append((label, lbl_latin))
        elif not self.v2_session.is_editable_key(evdev_name):
            btn.add_css_class("key-fixed")
            btn.set_sensitive(True)
            btn.connect("clicked", lambda _, k=evdev_name, l=label: self._v2_on_key_clicked(k, l))
            btn.set_tooltip_text(f"{label} - Vowel key")
            v_sz = calc_label_font_size("vowel", self._current_unit_width)
            lbl_amharic._label_type = "vowel"
            lbl_amharic._font_size_px = v_sz
            lock_img.set_visible(False)
            lbl_amharic.set_markup(f"<span size='{int(v_sz * 1024 * 72 / 96)}'>vowel</span>")
            lbl_amharic.add_css_class("key-fixed-tag")
            lbl_amharic.add_css_class("dim-label")
            bottom_box.set_visible(True)
        else:
            btn.set_sensitive(True)
            btn.connect("clicked", lambda _, k=evdev_name, l=label: self._v2_on_key_clicked(k, l))
            lbl_amharic.add_css_class("ethiopic")

            entry = self.v2_session.get_entry(self._current_layer, evdev_name)
            char_val = ""
            if isinstance(entry, list) and entry:
                char_val = entry[0]
            elif isinstance(entry, str):
                char_val = entry

            if char_val:
                btn.add_css_class("key-assigned")
                lbl_amharic.set_markup(f"<span size='medium' weight='bold'>{char_val}</span>")
                btn.set_tooltip_text(f"{label} - {char_val}")
                bottom_box.set_visible(True)
            else:
                btn.add_css_class("key-empty")
                lbl_amharic.set_text(" ")
                btn.set_tooltip_text(f"{label} - empty")
                if label == "Space":
                    bottom_box.set_visible(False)
                    lbl_latin.set_halign(Gtk.Align.CENTER)
                else:
                    bottom_box.set_visible(True)

        btn.set_child(content)
        return btn, lbl_latin, lbl_amharic

    def _v2_highlight_selected_key(self, selected_evdev: str | None) -> None:
        """Highlight the currently selected key on the visual keyboard."""
        for evdev_name, (btn, _, _) in self._key_button_map.items():
            if selected_evdev and evdev_name == selected_evdev:
                btn.add_css_class("key-selected")
            else:
                btn.remove_css_class("key-selected")

    def _scroll_edit_panel_into_view(self) -> None:
        """Ensure the edit panel is scrolled into view on smaller displays."""
        def _do_scroll() -> bool:
            if hasattr(self, "v2_scrolled") and self.v2_scrolled and hasattr(self, "v2_edit_panel"):
                v_adj = self.v2_scrolled.get_vadjustment()
                content = self.v2_scrolled.get_child()
                if v_adj and content:
                    ok, bounds = self.v2_edit_panel.compute_bounds(content)
                    if ok:
                        bottom = bounds.get_y() + bounds.get_height() + 8
                        page_size = v_adj.get_page_size()
                        cur = v_adj.get_value()
                        if bottom > cur + page_size:
                            v_adj.set_value(max(0.0, bottom - page_size))
            return False

        GLib.idle_add(_do_scroll)

    def _v2_on_key_clicked(self, evdev_name: str, label: str) -> None:
        if not self.v2_session.is_editable_key(evdev_name):
            self._v2_selected_key = None
            self._v2_highlight_selected_key(evdev_name)
            self.v2_placeholder.set_visible(True)
            self.v2_editor_container.set_visible(False)
            form_num = self.v2_session.get_form_for_vowel_key(evdev_name)
            self._jump_to_vowel_row(form_num or 1)
            return

        self._v2_selected_key = evdev_name
        self._v2_highlight_selected_key(evdev_name)
        self._v2_populate_edit_panel(evdev_name, label)
        self._scroll_edit_panel_into_view()

    def _v2_populate_edit_panel(
        self, evdev_name: str, label: str | None = None
    ) -> None:
        self.v2_placeholder.set_visible(False)
        self.v2_editor_container.set_visible(False)

        while child := self.v2_forms_box.get_first_child():
            self.v2_forms_box.remove(child)

        short_lbl = label or KEY_LABEL_MAP.get(evdev_name, evdev_name.replace("KEY_", ""))
        layer_badge_text = "Normal layer" if self._current_layer == "base" else "Shift layer"

        if not self.v2_session.is_editable_key(evdev_name):
            self.v2_placeholder.set_visible(True)
            return

        self.v2_editor_container.set_visible(True)
        self.v2_key_title.set_text(f"Key {short_lbl}")
        self.v2_layer_badge.set_text(layer_badge_text)

        entry = self.v2_session.get_entry(self._current_layer, evdev_name)
        panel_state = decide_panel_state(self._current_layer, evdev_name, entry, label)

        if panel_state.entry_type == "family":
            self.v2_subtitle_prefix.set_text("Family: ")
            self.v2_subtitle_char.set_text(entry[0])
            self.v2_subtitle_char.set_visible(True)
            self.v2_direct_lbl.set_visible(False)
            self.v2_forms_box.set_visible(True)

            shortcuts = get_v2_key_shortcuts(
                self.v2_session.to_layout_dict(), evdev_name, short_lbl
            )

            for idx, ch in enumerate(entry[:7]):
                btn = Gtk.Button()
                btn.add_css_class("form-tile")
                btn_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                btn_box.set_valign(Gtk.Align.CENTER)
                btn_box.set_halign(Gtk.Align.CENTER)

                sc_text = shortcuts[idx] if idx < len(shortcuts) else f"form {idx+1}"
                lbl_sc = Gtk.Label(label=sc_text)
                lbl_sc.add_css_class("form-shortcut")

                lbl_c = Gtk.Label(label=ch)
                lbl_c.add_css_class("title-3")
                lbl_c.add_css_class("ethiopic")

                btn_box.append(lbl_sc)
                btn_box.append(lbl_c)
                btn.set_child(btn_box)

                form_idx = idx + 1
                btn.connect(
                    "clicked",
                    lambda _, fi=form_idx: self._on_v2_open_single_letter_picker(
                        evdev_name, fi, entry
                    ),
                )
                self.v2_forms_box.append(btn)

            self.btn_replace_family.set_label("Replace whole family...")
            self._set_action_btn_visible(self.btn_replace_family, True)
            self._set_action_btn_visible(self.btn_change_direct, False)
            self._set_action_btn_visible(self.btn_clear_key, True)
            self._set_action_btn_visible(self.btn_reset_key, True)

        elif panel_state.entry_type == "direct":
            self.v2_subtitle_prefix.set_text("Direct character: ")
            self.v2_subtitle_char.set_text(entry)
            self.v2_subtitle_char.set_visible(True)
            self.v2_direct_lbl.set_visible(False)
            self.v2_forms_box.set_visible(False)

            self._set_action_btn_visible(self.btn_replace_family, False)
            self.btn_change_direct.set_label("Change")
            self._set_action_btn_visible(self.btn_change_direct, True)
            self._set_action_btn_visible(self.btn_clear_key, True)
            self._set_action_btn_visible(self.btn_reset_key, True)

        else:
            self.v2_subtitle_prefix.set_text("No assignment")
            self.v2_subtitle_char.set_text("")
            self.v2_subtitle_char.set_visible(False)
            self.v2_direct_lbl.set_visible(False)
            self.v2_forms_box.set_visible(False)

            self.btn_replace_family.set_label("Assign a family")
            self._set_action_btn_visible(self.btn_replace_family, True)
            self.btn_change_direct.set_label("Assign a character")
            self._set_action_btn_visible(self.btn_change_direct, True)
            self._set_action_btn_visible(self.btn_clear_key, False)
            self._set_action_btn_visible(self.btn_reset_key, False)

    def _on_v2_open_family_picker(self) -> None:
        if not self._v2_selected_key:
            return
        evdev_name = self._v2_selected_key
        win = self.get_root() if hasattr(self, "get_root") else None
        parent_win = win if isinstance(win, Gtk.Window) else None

        try:
            dialog = FamilyPickerDialog(
                parent_window=parent_win,
                on_select=lambda forms: self._v2_on_family_picked(evdev_name, forms),
            )
            dialog.connect("destroy", lambda _: self._v2_refresh_all())
            dialog.present()
        except Exception as exc:
            logger.exception("Failed to open FamilyPickerDialog: %s", exc)
            self._show_banner(
                f"Could not open the letter picker ({type(exc).__name__}).",
                is_error=True,
            )

    def _on_v2_open_single_letter_picker(
        self, evdev_name: str, form_idx: int, forms: list[str]
    ) -> None:
        win = self.get_root() if hasattr(self, "get_root") else None
        parent_win = win if isinstance(win, Gtk.Window) else None

        try:
            dialog = SingleLetterPickerDialog(
                parent_window=parent_win,
                form_index=form_idx,
                current_family_forms=forms,
                on_select=lambda char: self._v2_on_form_picked(evdev_name, form_idx, char),
            )
            dialog.connect("destroy", lambda _: self._v2_refresh_all())
            dialog.present()
        except Exception as exc:
            logger.exception("Failed to open SingleLetterPickerDialog: %s", exc)
            self._show_banner(
                f"Could not open the letter picker ({type(exc).__name__}).",
                is_error=True,
            )

    def _on_v2_open_direct_picker(self) -> None:
        if not self._v2_selected_key:
            return
        evdev_name = self._v2_selected_key
        entry = self.v2_session.get_entry(self._current_layer, evdev_name)
        curr_char = entry if isinstance(entry, str) else None

        win = self.get_root() if hasattr(self, "get_root") else None
        parent_win = win if isinstance(win, Gtk.Window) else None

        try:
            dialog = DirectEntryPickerDialog(
                parent_window=parent_win,
                current_char=curr_char,
                on_select=lambda char: self._v2_on_direct_picked(evdev_name, char),
            )
            dialog.connect("destroy", lambda _: self._v2_refresh_all())
            dialog.present()
        except Exception as exc:
            logger.exception("Failed to open DirectEntryPickerDialog: %s", exc)
            self._show_banner(
                f"Could not open the letter picker ({type(exc).__name__}).",
                is_error=True,
            )

    def _v2_on_family_picked(self, evdev_name: str, forms: list[str]) -> None:
        ok, msg = self.v2_session.set_family(self._current_layer, evdev_name, forms)
        if ok:
            self._v2_refresh_all()
        else:
            self._show_banner(msg, is_error=True)

    def _v2_on_form_picked(self, evdev_name: str, form_idx: int, char: str) -> None:
        ok, msg = self.v2_session.set_form(self._current_layer, evdev_name, form_idx, char)
        if ok:
            self._v2_refresh_all()
        else:
            self._show_banner(msg, is_error=True)

    def _v2_on_direct_picked(self, evdev_name: str, char: str) -> None:
        ok, msg = self.v2_session.set_direct(self._current_layer, evdev_name, char)
        if ok:
            self._v2_refresh_all()
        else:
            self._show_banner(msg, is_error=True)

    def _on_v2_clear_key_clicked(self) -> None:
        if not self._v2_selected_key:
            return
        self.v2_session.clear(self._current_layer, self._v2_selected_key)
        self._v2_refresh_all()

    def _on_v2_reset_key_clicked(self) -> None:
        if not self._v2_selected_key:
            return
        self.v2_session.reset_key(self._current_layer, self._v2_selected_key)
        self._v2_refresh_all()
        msg = decide_reset_status_message(
            "reset_key", self.v2_session.is_dirty, self._v2_selected_key
        )
        self._show_banner(msg, is_error=False)

    def _on_v2_reset_all_clicked(self) -> None:
        win = self.get_root() if hasattr(self, "get_root") else None
        parent_win = win if isinstance(win, Gtk.Window) else None

        def do_reset() -> None:
            self.v2_session.reset_all()
            self._v2_refresh_all()
            msg = decide_reset_status_message("reset_all", self.v2_session.is_dirty)
            self._show_banner(msg, is_error=False)

        if HAS_ADW and hasattr(Adw, "AlertDialog"):
            dialog = Adw.AlertDialog(
                heading="Reset All to Default?",
                body="This will reset all key assignments on all layers to the bundled default layout. Unsaved changes will be replaced in memory.",
            )
            dialog.add_response("cancel", "Cancel")
            dialog.add_response("reset", "Reset All")
            dialog.set_response_appearance("reset", Adw.ResponseAppearance.DESTRUCTIVE)
            dialog.set_default_response("cancel")
            dialog.set_close_response("cancel")

            def on_response(_dialog: Adw.AlertDialog, response: str) -> None:
                if response == "reset":
                    do_reset()

            dialog.connect("response", on_response)
            if parent_win:
                dialog.present(parent_win)
            else:
                do_reset()
        elif hasattr(Gtk, "AlertDialog"):
            alert = Gtk.AlertDialog(
                message="Reset All to Default?",
                detail="This will reset all key assignments on all layers to the bundled default layout.",
                buttons=["Cancel", "Reset All"],
                cancel_button=0,
                default_button=0,
            )

            def on_alert_finish(_alert: Gtk.AlertDialog, result: Any) -> None:
                try:
                    idx = alert.choose_finish(result)
                    if idx == 1:
                        do_reset()
                except Exception:
                    pass

            alert.choose(parent_win, None, on_alert_finish)
        else:
            do_reset()

    def _on_v2_save_clicked(self) -> None:
        try:
            curr_layout = self.v2_session.to_layout_dict()
        except ValueError as exc:
            self._show_banner(f"Cannot save: {exc}", is_error=True)
            return

        res = self.config_manager.save_layout(self.layout_key, curr_layout)
        if res.ok:
            self.v2_session.load(curr_layout)
            self.status_banner.set_visible(False)
            self._v2_refresh_all()
            self._show_save_toast("Saved. Applies when you click into a text field.")
        else:
            err_str = "; ".join(res.errors)
            self._show_banner(f"Failed to save layout: {err_str}", is_error=True)

    def _show_save_toast(self, message: str) -> None:
        """Show a toast notification on save (plain label fallback if Adw.Toast unavailable)."""
        win = self.get_root() if hasattr(self, "get_root") else None
        if HAS_ADW and hasattr(Adw, "Toast") and win and hasattr(win, "add_toast"):
            win.add_toast(Adw.Toast.new(message))
            return
        if hasattr(self, "save_fallback_toast"):
            self.save_fallback_toast.set_text(message)
            self.save_fallback_toast.set_visible(True)

    def _build_save_bar(self) -> Gtk.Revealer:
        """Build the sticky bottom save bar inside a Gtk.Revealer."""
        revealer = Gtk.Revealer()
        revealer.set_transition_type(Gtk.RevealerTransitionType.SLIDE_UP)
        revealer.set_transition_duration(180)
        revealer.set_reveal_child(self.v2_session.is_dirty)

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        outer.add_css_class("save-bar")

        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        flow.set_max_children_per_line(3)
        flow.set_min_children_per_line(1)
        flow.set_column_spacing(8)
        flow.set_row_spacing(6)
        flow.set_hexpand(True)

        self.bar_unsaved_lbl = Gtk.Label(label="● Unsaved changes", halign=Gtk.Align.START)
        self.bar_unsaved_lbl.add_css_class("unsaved-indicator")
        self.bar_unsaved_lbl.set_hexpand(True)
        flow.append(self.bar_unsaved_lbl)

        self.bar_btn_discard = Gtk.Button(label="Discard changes")
        self.bar_btn_discard.set_sensitive(self.v2_session.is_dirty)
        self.bar_btn_discard.connect("clicked", lambda _: self.discard_changes())
        flow.append(self.bar_btn_discard)

        self.bar_btn_save = Gtk.Button(label="Save")
        self.bar_btn_save.add_css_class("suggested-action")
        self.bar_btn_save.set_tooltip_text("Save changes (Ctrl+S)")
        self.bar_btn_save.set_sensitive(self.v2_session.is_dirty)
        self.bar_btn_save.connect("clicked", lambda _: self._on_v2_save_clicked())
        flow.append(self.bar_btn_save)

        outer.append(flow)

        self.save_fallback_toast = Gtk.Label(label="", halign=Gtk.Align.START, visible=False)
        self.save_fallback_toast.add_css_class("dim-label")
        self.save_fallback_toast.set_wrap(True)
        outer.append(self.save_fallback_toast)

        revealer.set_child(outer)
        return revealer

    def _on_page_key_pressed(
        self, _ctrl: Gtk.EventControllerKey, keyval: int, _keycode: int, state: int
    ) -> bool:
        ctrl_held = bool(state & Gdk.ModifierType.CONTROL_MASK)
        if ctrl_held and keyval in (Gdk.KEY_s, Gdk.KEY_S):
            return self.handle_save_shortcut()
        return False

    def handle_save_shortcut(self) -> bool:
        """Trigger Save on Ctrl+S when there are unsaved changes."""
        if self.is_v2 and hasattr(self, "v2_session") and self.v2_session.is_dirty:
            self._on_v2_save_clicked()
            return True
        return False

    def _v2_refresh_keyboard_view(self) -> None:
        disp = Gdk.Display.get_default()
        theme = Gtk.IconTheme.get_for_display(disp) if disp else None
        has_lock_icon = bool(theme and theme.has_icon("changes-prevent-symbolic"))

        for evdev_name, (btn, lbl_latin, lbl_amharic) in self._key_button_map.items():
            btn.remove_css_class("key-assigned")
            btn.remove_css_class("key-empty")
            btn.remove_css_class("key-fixed")
            btn.remove_css_class("key-modifier")

            label = getattr(lbl_latin, "_raw_label", lbl_latin.get_text())

            if not evdev_name or evdev_name not in ALLOWED_KEYS:
                btn.add_css_class("key-modifier")
                btn.set_sensitive(False)
                btn.set_tooltip_text(label)
                if hasattr(lbl_amharic, "_bottom_box"):
                    lbl_amharic._bottom_box.set_visible(False)
                continue

            if not self.v2_session.is_editable_key(evdev_name):
                btn.add_css_class("key-fixed")
                btn.set_sensitive(True)
                btn.set_tooltip_text(f"{label} - Vowel key")
                v_sz = calc_label_font_size("vowel", self._current_unit_width)
                lbl_amharic._label_type = "vowel"
                lbl_amharic._font_size_px = v_sz
                if hasattr(lbl_amharic, "_lock_img"):
                    lbl_amharic._lock_img.set_visible(False)
                lbl_amharic.set_markup(f"<span size='{int(v_sz * 1024 * 72 / 96)}'>vowel</span>")
                lbl_amharic.remove_css_class("ethiopic")
                lbl_amharic.add_css_class("key-fixed-tag")
                lbl_amharic.add_css_class("dim-label")
                if hasattr(lbl_amharic, "_bottom_box"):
                    lbl_amharic._bottom_box.set_visible(True)
                continue

            btn.set_sensitive(True)
            lbl_amharic.remove_css_class("key-fixed-tag")
            lbl_amharic.remove_css_class("dim-label")
            lbl_amharic.add_css_class("ethiopic")
            if hasattr(lbl_amharic, "_lock_img"):
                lbl_amharic._lock_img.set_visible(False)

            entry = self.v2_session.get_entry(self._current_layer, evdev_name)
            char_val = ""
            if isinstance(entry, list) and entry:
                char_val = entry[0]
            elif isinstance(entry, str):
                char_val = entry

            if char_val:
                btn.add_css_class("key-assigned")
                lbl_amharic.set_markup(f"<span size='medium' weight='bold'>{char_val}</span>")
                btn.set_tooltip_text(f"{label} - {char_val}")
                if hasattr(lbl_amharic, "_bottom_box"):
                    lbl_amharic._bottom_box.set_visible(True)
            else:
                btn.add_css_class("key-empty")
                lbl_amharic.set_text(" ")
                btn.set_tooltip_text(f"{label} - empty")
                if hasattr(lbl_amharic, "_bottom_box"):
                    if label == "Space":
                        lbl_amharic._bottom_box.set_visible(False)
                        lbl_latin.set_halign(Gtk.Align.CENTER)
                    else:
                        lbl_amharic._bottom_box.set_visible(True)

    def _v2_scale_key_labels(self) -> None:
        """Update font sizes of all key labels based on current unit width."""
        disp = Gdk.Display.get_default()
        theme = Gtk.IconTheme.get_for_display(disp) if disp else None
        has_lock_icon = bool(theme and theme.has_icon("changes-prevent-symbolic"))

        for evdev_name, (btn, lbl_latin, lbl_amharic) in self._key_button_map.items():
            l_type = getattr(lbl_latin, "_label_type", "corner")
            sz = calc_label_font_size(l_type, self._current_unit_width)
            lbl_latin._font_size_px = sz
            label_text = getattr(lbl_latin, "_raw_label", lbl_latin.get_text())
            lbl_latin.set_markup(f"<span size='{int(sz * 1024 * 72 / 96)}'>{label_text}</span>")

            if getattr(lbl_amharic, "_label_type", None) == "vowel":
                v_sz = calc_label_font_size("vowel", self._current_unit_width)
                lbl_amharic._font_size_px = v_sz
                lbl_amharic.set_markup(f"<span size='{int(v_sz * 1024 * 72 / 96)}'>vowel</span>")

        for key_label, lbl in self._modifier_labels:
            sz = calc_label_font_size("modifier", self._current_unit_width)
            lbl._font_size_px = sz
            lbl.set_markup(f"<span size='{int(sz * 1024 * 72 / 96)}'>{key_label}</span>")

    def get_all_key_label_font_sizes(self) -> list[tuple[str, str, int]]:
        """Return list of (key_name_or_label, label_type, font_size_px) for all key labels."""
        results = []
        for evdev_name, (btn, lbl_latin, lbl_amharic) in self._key_button_map.items():
            l_type = getattr(lbl_latin, "_label_type", "corner")
            sz = getattr(lbl_latin, "_font_size_px", calc_label_font_size(l_type, self._current_unit_width))
            results.append((evdev_name, l_type, sz))
            if getattr(lbl_amharic, "_label_type", None) == "vowel":
                v_sz = getattr(lbl_amharic, "_font_size_px", calc_label_font_size("vowel", self._current_unit_width))
                results.append((f"{evdev_name}_vowel", "vowel", v_sz))
        for key_label, lbl in self._modifier_labels:
            sz = getattr(lbl, "_font_size_px", calc_label_font_size("modifier", self._current_unit_width))
            results.append((key_label, "modifier", sz))
        return results

    def _v2_refresh_all(self) -> None:
        self._v2_refresh_keyboard_view()
        if self._v2_selected_key:
            self._v2_populate_edit_panel(self._v2_selected_key)
            self._v2_highlight_selected_key(self._v2_selected_key)
        else:
            self._v2_highlight_selected_key(None)
        if hasattr(self, "_vowel_row_widgets"):
            self._refresh_vowel_keys_card()
        if hasattr(self, "_cseq_rows_box"):
            self._refresh_consonant_sequences_card()
        self._v2_update_button_states()
        self._v2_update_duplicates()

    def _build_vowel_keys_card(self) -> Gtk.Widget:
        """Build the Vowel keys configuration card below the keyboard chart."""
        self._updating_vowel_ui = False
        self._vowel_table_mode = "consonants"
        self._vowel_row_widgets: dict[
            int, tuple[Gtk.Widget, list[Gtk.DropDown], Gtk.Label, Gtk.Label, list[str]]
        ] = {}
        self._standalone_row_widgets: dict[
            int, tuple[Gtk.Widget, list[Gtk.DropDown], Gtk.Label, Gtk.Label, list[str]]
        ] = {}

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        card.add_css_class("editor-card")
        card.set_margin_top(4)

        # Header with title and Reset vowel keys button (wraps on narrow widths)
        header_flow = Gtk.FlowBox()
        header_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        header_flow.set_max_children_per_line(2)
        header_flow.set_min_children_per_line(1)
        header_flow.set_column_spacing(8)
        header_flow.set_row_spacing(6)
        header_flow.set_hexpand(True)

        title_lbl = Gtk.Label(label="Vowel keys", halign=Gtk.Align.START)
        title_lbl.add_css_class("title-3")
        title_lbl.set_hexpand(True)
        header_flow.append(title_lbl)

        btn_reset_vowels = Gtk.Button(label="Reset vowel keys")
        btn_reset_vowels.set_halign(Gtk.Align.END)
        btn_reset_vowels.connect("clicked", lambda _: self._on_reset_vowel_keys_clicked())
        header_flow.append(btn_reset_vowels)
        card.append(header_flow)

        # Table selector: Consonants / Plain vowels / Shift vowels (wraps cleanly at 360px)
        mode_flow = Gtk.FlowBox()
        mode_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        mode_flow.set_max_children_per_line(4)
        mode_flow.set_min_children_per_line(1)
        mode_flow.set_column_spacing(6)
        mode_flow.set_row_spacing(6)
        mode_flow.set_halign(Gtk.Align.START)

        mode_lbl = Gtk.Label(label="Table for:", halign=Gtk.Align.START)
        mode_lbl.add_css_class("heading")
        mode_lbl.set_valign(Gtk.Align.CENTER)
        mode_flow.append(mode_lbl)

        self._vowel_mode_buttons: dict[str, Gtk.ToggleButton] = {}
        first_btn: Gtk.ToggleButton | None = None
        for mode_id, mode_title in (
            ("consonants", "Consonants"),
            ("normal", "Plain vowels"),
            ("shift", "Shift vowels"),
        ):
            tbtn = Gtk.ToggleButton(label=mode_title)
            if first_btn is None:
                first_btn = tbtn
                tbtn.set_active(True)
            else:
                tbtn.set_group(first_btn)
            tbtn.connect(
                "toggled",
                lambda b, m=mode_id: self._on_vowel_table_mode_toggled(m) if b.get_active() else None,
            )
            mode_flow.append(tbtn)
            self._vowel_mode_buttons[mode_id] = tbtn
        card.append(mode_flow)

        self._vowel_desc_lbl = Gtk.Label(
            label="Choose a 1-to-3-key sequence for each vowel form. Form 6 is always the consonant alone.",
            halign=Gtk.Align.START,
        )
        self._vowel_desc_lbl.add_css_class("dim-label")
        self._vowel_desc_lbl.set_wrap(True)
        card.append(self._vowel_desc_lbl)

        option_values: list[str] = [NONE_SENTINEL] + list(ASSIGNABLE_VOWEL_KEYS)
        option_labels: list[str] = ["None"] + [key_to_short_label(k) for k in ASSIGNABLE_VOWEL_KEYS]

        self._vowel_consonant_rows_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for form_num in EDITABLE_VOWEL_FORMS:
            row_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)

            top_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            top_bar.set_valign(Gtk.Align.CENTER)

            form_lbl = Gtk.Label(label=f"Form {form_num}", halign=Gtk.Align.START)
            form_lbl.set_width_chars(6)
            form_lbl.set_xalign(0.0)
            form_lbl.add_css_class("heading")
            top_bar.append(form_lbl)

            ex_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
            ex_box.set_valign(Gtk.Align.CENTER)
            ex_box.set_hexpand(True)
            ex_box.set_halign(Gtk.Align.END)

            ex_latin = Gtk.Label(label="", halign=Gtk.Align.END)
            ex_latin.add_css_class("dim-label")
            ex_ethiopic = Gtk.Label(label="", halign=Gtk.Align.START)
            ex_ethiopic.add_css_class("ethiopic")
            ex_box.append(ex_latin)
            ex_box.append(ex_ethiopic)
            top_bar.append(ex_box)
            row_box.append(top_bar)

            dd_flow = Gtk.FlowBox()
            dd_flow.set_selection_mode(Gtk.SelectionMode.NONE)
            dd_flow.set_max_children_per_line(3)
            dd_flow.set_min_children_per_line(1)
            dd_flow.set_column_spacing(6)
            dd_flow.set_row_spacing(4)
            dd_flow.set_halign(Gtk.Align.START)

            dropdowns: list[Gtk.DropDown] = []
            for pos in range(3):
                model = Gtk.StringList.new(option_labels)
                dd = Gtk.DropDown(model=model)
                dd.set_valign(Gtk.Align.CENTER)
                dd.connect(
                    "notify::selected",
                    lambda _dd, _pspec, fn=form_num: self._on_vowel_dropdown_changed(fn),
                )
                dd_flow.append(dd)
                dropdowns.append(dd)

            row_box.append(dd_flow)
            self._vowel_consonant_rows_box.append(row_box)
            self._vowel_row_widgets[form_num] = (
                row_box,
                dropdowns,
                ex_latin,
                ex_ethiopic,
                option_values,
            )

        card.append(self._vowel_consonant_rows_box)

        # Standalone vowel-family panel (for Plain vowels and Shift vowels)
        self._standalone_panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._standalone_panel.set_visible(False)

        self._standalone_empty_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        empty_lbl = Gtk.Label(
            label="This layout does not have a customizable table for this layer yet.",
            halign=Gtk.Align.START,
        )
        empty_lbl.add_css_class("dim-label")
        empty_lbl.set_wrap(True)
        self._standalone_empty_box.append(empty_lbl)
        btn_add_table = Gtk.Button(label="Add table")
        btn_add_table.set_halign(Gtk.Align.START)
        btn_add_table.connect("clicked", lambda _: self._on_add_standalone_table_clicked())
        self._standalone_empty_box.append(btn_add_table)
        self._standalone_panel.append(self._standalone_empty_box)

        self._standalone_editor_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

        fam_flow = Gtk.FlowBox()
        fam_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        fam_flow.set_max_children_per_line(3)
        fam_flow.set_min_children_per_line(1)
        fam_flow.set_column_spacing(8)
        fam_flow.set_row_spacing(6)
        fam_flow.set_hexpand(True)

        fam_title = Gtk.Label(label="Family:", halign=Gtk.Align.START)
        fam_title.add_css_class("heading")
        fam_flow.append(fam_title)

        self._standalone_family_lbl = Gtk.Label(label="", halign=Gtk.Align.START)
        self._standalone_family_lbl.add_css_class("ethiopic")
        self._standalone_family_lbl.set_wrap(True)
        fam_flow.append(self._standalone_family_lbl)

        btn_change_fam = Gtk.Button(label="Change family...")
        btn_change_fam.set_halign(Gtk.Align.END)
        btn_change_fam.connect("clicked", lambda _: self._on_change_standalone_family_clicked())
        fam_flow.append(btn_change_fam)
        self._standalone_editor_box.append(fam_flow)

        for form_num in STANDALONE_FORMS:
            row_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)

            top_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            top_bar.set_valign(Gtk.Align.CENTER)

            form_lbl = Gtk.Label(label=f"Form {form_num}", halign=Gtk.Align.START)
            form_lbl.set_width_chars(6)
            form_lbl.set_xalign(0.0)
            form_lbl.add_css_class("heading")
            top_bar.append(form_lbl)

            ex_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
            ex_box.set_valign(Gtk.Align.CENTER)
            ex_box.set_hexpand(True)
            ex_box.set_halign(Gtk.Align.END)

            ex_latin = Gtk.Label(label="", halign=Gtk.Align.END)
            ex_latin.add_css_class("dim-label")
            ex_ethiopic = Gtk.Label(label="", halign=Gtk.Align.START)
            ex_ethiopic.add_css_class("ethiopic")
            ex_box.append(ex_latin)
            ex_box.append(ex_ethiopic)
            top_bar.append(ex_box)
            row_box.append(top_bar)

            dd_flow = Gtk.FlowBox()
            dd_flow.set_selection_mode(Gtk.SelectionMode.NONE)
            dd_flow.set_max_children_per_line(3)
            dd_flow.set_min_children_per_line(1)
            dd_flow.set_column_spacing(6)
            dd_flow.set_row_spacing(4)
            dd_flow.set_halign(Gtk.Align.START)

            dropdowns: list[Gtk.DropDown] = []
            for pos in range(3):
                model = Gtk.StringList.new(option_labels)
                dd = Gtk.DropDown(model=model)
                dd.set_valign(Gtk.Align.CENTER)
                dd.connect(
                    "notify::selected",
                    lambda _dd, _pspec, fn=form_num: self._on_standalone_dropdown_changed(fn),
                )
                dd_flow.append(dd)
                dropdowns.append(dd)

            row_box.append(dd_flow)
            self._standalone_editor_box.append(row_box)
            self._standalone_row_widgets[form_num] = (
                row_box,
                dropdowns,
                ex_latin,
                ex_ethiopic,
                option_values,
            )

        self._standalone_panel.append(self._standalone_editor_box)
        card.append(self._standalone_panel)

        self._refresh_vowel_keys_card()
        return card

    def _on_vowel_table_mode_toggled(self, mode: str) -> None:
        self._vowel_table_mode = mode
        self._refresh_vowel_keys_card()

    def _refresh_vowel_keys_card(self) -> None:
        if not hasattr(self, "_vowel_row_widgets"):
            return
        mode = getattr(self, "_vowel_table_mode", "consonants")
        is_consonants = mode == "consonants"
        if hasattr(self, "_vowel_desc_lbl"):
            self._vowel_desc_lbl.set_visible(is_consonants)
        if hasattr(self, "_vowel_consonant_rows_box"):
            self._vowel_consonant_rows_box.set_visible(is_consonants)
        if hasattr(self, "_standalone_panel"):
            self._standalone_panel.set_visible(not is_consonants)

        if not is_consonants:
            self._refresh_standalone_panel(mode)
            return

        self._updating_vowel_ui = True
        try:
            seqs = self.v2_session.get_vowel_sequences()
            example = self.v2_session.get_vowel_example_consonant()

            for form_num, (
                _row_box,
                dropdowns,
                ex_latin,
                ex_ethiopic,
                option_values,
            ) in self._vowel_row_widgets.items():
                seq = seqs.get(form_num, [])

                for pos, dd in enumerate(dropdowns):
                    val = seq[pos] if pos < len(seq) else NONE_SENTINEL
                    if val in option_values:
                        dd.set_selected(option_values.index(val))
                    else:
                        dd.set_selected(0)
                    dd.set_sensitive(pos == 0 or pos <= len(seq))

                # Update live example
                if not seq:
                    ex_latin.set_text("Unassigned")
                    ex_ethiopic.set_text("")
                elif example is None:
                    ex_latin.set_text(" + ".join(key_to_typing_char(k) for k in seq))
                    ex_ethiopic.set_text("")
                else:
                    c_char, forms = example
                    eth_char = forms[form_num - 1]
                    parts = [c_char] + [key_to_typing_char(k) for k in seq]
                    ex_latin.set_text(" + ".join(parts) + " =")
                    ex_ethiopic.set_text(eth_char)
        finally:
            self._updating_vowel_ui = False

    def _refresh_standalone_panel(self, layer: str) -> None:
        if not hasattr(self, "_standalone_row_widgets"):
            return
        table = self.v2_session.get_standalone_table(layer)
        has_table = table is not None
        self._standalone_empty_box.set_visible(not has_table)
        self._standalone_editor_box.set_visible(has_table)
        if not has_table or table is None:
            return

        self._updating_vowel_ui = True
        try:
            fam = table.get("family", [])
            self._standalone_family_lbl.set_text("  ".join(str(x) for x in fam))
            raw_seqs = table.get("sequences", {})
            prefix = "Shift + " if layer == "shift" else ""

            for form_num, (
                _row_box,
                dropdowns,
                ex_latin,
                ex_ethiopic,
                option_values,
            ) in self._standalone_row_widgets.items():
                seq = raw_seqs.get(str(form_num), [])
                if not isinstance(seq, list):
                    seq = []
                for pos, dd in enumerate(dropdowns):
                    val = seq[pos] if pos < len(seq) else NONE_SENTINEL
                    if val in option_values:
                        dd.set_selected(option_values.index(val))
                    else:
                        dd.set_selected(0)
                    dd.set_sensitive(pos == 0 or pos <= len(seq))

                if not seq:
                    ex_latin.set_text("Unassigned")
                    ex_ethiopic.set_text("")
                else:
                    eth_char = fam[form_num - 1] if len(fam) == 7 else ""
                    keys_str = " + ".join(prefix + key_to_typing_char(k) for k in seq)
                    ex_latin.set_text(f"{keys_str} =")
                    ex_ethiopic.set_text(eth_char)
        finally:
            self._updating_vowel_ui = False

    def _on_add_standalone_table_clicked(self) -> None:
        mode = getattr(self, "_vowel_table_mode", "consonants")
        if mode not in ("normal", "shift"):
            return
        ok, msg = self.v2_session.add_standalone_table(mode)
        if ok:
            self._v2_refresh_all()
            self._show_banner(msg, is_error=False)
        else:
            self._show_banner(msg, is_error=True)

    def _on_change_standalone_family_clicked(self) -> None:
        mode = getattr(self, "_vowel_table_mode", "consonants")
        if mode not in ("normal", "shift"):
            return
        win = self.get_root() if hasattr(self, "get_root") else None
        parent_win = win if isinstance(win, Gtk.Window) else None

        def _on_picked(forms: list[str]) -> None:
            ok, msg = self.v2_session.set_standalone_family(mode, list(forms))
            if ok:
                self._v2_refresh_all()
            else:
                self._show_banner(msg, is_error=True)

        try:
            dialog = FamilyPickerDialog(
                parent_window=parent_win,
                on_select=_on_picked,
            )
            dialog.connect("destroy", lambda _: self._v2_refresh_all())
            dialog.present()
        except Exception as exc:
            logger.exception("Failed to open FamilyPickerDialog: %s", exc)
            self._show_banner(
                f"Could not open the letter picker ({type(exc).__name__}).",
                is_error=True,
            )

    def _on_standalone_dropdown_changed(self, form_num: int) -> None:
        if getattr(self, "_updating_vowel_ui", False):
            return
        mode = getattr(self, "_vowel_table_mode", "consonants")
        if mode not in ("normal", "shift"):
            return
        row_tuple = self._standalone_row_widgets.get(form_num)
        if not row_tuple:
            return
        _, dropdowns, _, _, option_values = row_tuple

        new_seq: list[str] = []
        for dd in dropdowns:
            idx = dd.get_selected()
            if idx <= 0 or idx >= len(option_values):
                break
            new_seq.append(option_values[idx])

        ok, msg, conflict_form = self.v2_session.set_standalone_sequence(
            mode, form_num, new_seq or None, allow_swap=False
        )
        if ok:
            self._v2_refresh_all()
            return
        if conflict_form is not None:
            self._show_swap_standalone_dialog(mode, form_num, conflict_form, new_seq)
            return
        self._show_banner(msg, is_error=True)
        self._refresh_vowel_keys_card()

    def _show_swap_standalone_dialog(
        self, layer: str, form_num: int, conflict_form: int, target_seq: list[str]
    ) -> None:
        win = self.get_root() if hasattr(self, "get_root") else None
        parent_win = win if isinstance(win, Gtk.Window) else None
        seq_lbl = " + ".join(key_to_short_label(k) for k in target_seq)
        heading = f"Swap Form {form_num} and Form {conflict_form}?"
        body = (
            f"Sequence {seq_lbl} is already used for Form {conflict_form}. "
            f"Do you want to swap them?"
        )

        def do_swap() -> None:
            ok, msg, _ = self.v2_session.set_standalone_sequence(
                layer, form_num, target_seq, allow_swap=True
            )
            if ok:
                self._v2_refresh_all()
            else:
                self._show_banner(msg, is_error=True)
                self._refresh_vowel_keys_card()

        def do_cancel() -> None:
            self._refresh_vowel_keys_card()

        if HAS_ADW and hasattr(Adw, "AlertDialog") and parent_win:
            dialog = Adw.AlertDialog(heading=heading, body=body)
            dialog.add_response("cancel", "Cancel")
            dialog.add_response("swap", "Swap")
            dialog.set_response_appearance("swap", Adw.ResponseAppearance.SUGGESTED)
            dialog.set_default_response("cancel")
            dialog.set_close_response("cancel")

            def on_response(_dialog: Adw.AlertDialog, response: str) -> None:
                if response == "swap":
                    do_swap()
                else:
                    do_cancel()

            dialog.connect("response", on_response)
            dialog.present(parent_win)
        else:
            do_swap()

    def _jump_to_vowel_row(self, form_num: int) -> None:
        if not hasattr(self, "_vowel_row_widgets"):
            return
        row_tuple = self._vowel_row_widgets.get(form_num)
        if not row_tuple:
            return
        _row_box, dropdowns, _, _, _ = row_tuple
        dropdowns[0].grab_focus()

        def _scroll_to_card() -> bool:
            if hasattr(self, "v2_scrolled") and self.v2_scrolled:
                v_adj = self.v2_scrolled.get_vadjustment()
                if v_adj:
                    upper = v_adj.get_upper()
                    page_size = v_adj.get_page_size()
                    if upper > page_size:
                        v_adj.set_value(upper - page_size)
            return False

        GLib.idle_add(_scroll_to_card)

    def _on_vowel_dropdown_changed(self, form_num: int) -> None:
        if getattr(self, "_updating_vowel_ui", False):
            return
        row_tuple = self._vowel_row_widgets.get(form_num)
        if not row_tuple:
            return
        _, dropdowns, _, _, option_values = row_tuple

        new_seq: list[str] = []
        for dd in dropdowns:
            idx = dd.get_selected()
            if idx <= 0 or idx >= len(option_values):
                break
            new_seq.append(option_values[idx])

        ok, msg, conflict_form = self.v2_session.set_vowel_sequence(
            form_num, new_seq or None, allow_swap=False
        )
        if ok:
            self._v2_refresh_all()
            return

        if conflict_form is not None:
            self._show_swap_vowel_dialog(form_num, conflict_form, new_seq)
            return

        self._show_banner(msg, is_error=True)
        self._refresh_vowel_keys_card()

    def _show_swap_vowel_dialog(
        self, form_num: int, conflict_form: int, target_seq: list[str]
    ) -> None:
        win = self.get_root() if hasattr(self, "get_root") else None
        parent_win = win if isinstance(win, Gtk.Window) else None
        seq_lbl = " + ".join(key_to_short_label(k) for k in target_seq)
        heading = f"Swap Form {form_num} and Form {conflict_form}?"
        body = (
            f"Sequence {seq_lbl} is already used for Form {conflict_form}. "
            f"Do you want to swap them?"
        )

        def do_swap() -> None:
            ok, msg, _ = self.v2_session.set_vowel_sequence(
                form_num, target_seq, allow_swap=True
            )
            if ok:
                self._v2_refresh_all()
            else:
                self._show_banner(msg, is_error=True)
                self._refresh_vowel_keys_card()

        def do_cancel() -> None:
            self._refresh_vowel_keys_card()

        if HAS_ADW and hasattr(Adw, "AlertDialog") and parent_win:
            dialog = Adw.AlertDialog(heading=heading, body=body)
            dialog.add_response("cancel", "Cancel")
            dialog.add_response("swap", "Swap")
            dialog.set_response_appearance("swap", Adw.ResponseAppearance.SUGGESTED)
            dialog.set_default_response("cancel")
            dialog.set_close_response("cancel")

            def on_response(_dialog: Adw.AlertDialog, response: str) -> None:
                if response == "swap":
                    do_swap()
                else:
                    do_cancel()

            dialog.connect("response", on_response)
            dialog.present(parent_win)
        elif hasattr(Gtk, "AlertDialog") and parent_win:
            alert = Gtk.AlertDialog(
                message=heading,
                detail=body,
                buttons=["Cancel", "Swap"],
                cancel_button=0,
                default_button=0,
            )

            def on_alert_finish(_alert: Gtk.AlertDialog, result: Any) -> None:
                try:
                    idx = alert.choose_finish(result)
                    if idx == 1:
                        do_swap()
                    else:
                        do_cancel()
                except Exception:
                    do_cancel()

            alert.choose(parent_win, None, on_alert_finish)
        else:
            do_swap()

    def _on_reset_vowel_keys_clicked(self) -> None:
        self.v2_session.reset_vowel_keys()
        self._v2_refresh_all()
        self._show_banner(
            "Vowel keys reset to default. Click Save to apply.",
            is_error=False,
        )

    def _build_consonant_sequences_card(self) -> Gtk.Widget:
        """Build the Consonant sequences card under Vowel keys."""
        self._updating_cseq_ui = False

        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        card.add_css_class("editor-card")
        card.set_margin_top(4)

        header_flow = Gtk.FlowBox()
        header_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        header_flow.set_max_children_per_line(3)
        header_flow.set_min_children_per_line(1)
        header_flow.set_column_spacing(8)
        header_flow.set_row_spacing(6)
        header_flow.set_hexpand(True)

        title_lbl = Gtk.Label(label="Consonant sequences", halign=Gtk.Align.START)
        title_lbl.add_css_class("title-3")
        title_lbl.set_hexpand(True)
        header_flow.append(title_lbl)

        btn_add = Gtk.Button(label="Add sequence")
        btn_add.add_css_class("suggested-action")
        btn_add.connect("clicked", lambda _: self._open_consonant_sequence_dialog(None))
        header_flow.append(btn_add)

        btn_reset = Gtk.Button(label="Reset to default")
        btn_reset.connect("clicked", lambda _: self._on_reset_consonant_sequences_clicked())
        header_flow.append(btn_reset)
        card.append(header_flow)

        self._cseq_rows_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        card.append(self._cseq_rows_box)

        card.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        # Break key row
        bk_flow = Gtk.FlowBox()
        bk_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        bk_flow.set_max_children_per_line(2)
        bk_flow.set_min_children_per_line(1)
        bk_flow.set_column_spacing(8)
        bk_flow.set_row_spacing(6)
        bk_flow.set_hexpand(True)

        bk_lbl = Gtk.Label(label="Break key", halign=Gtk.Align.START)
        bk_lbl.add_css_class("heading")
        bk_lbl.set_hexpand(True)
        bk_flow.append(bk_lbl)

        self._break_key_options: list[str] = [NONE_SENTINEL] + list(ASSIGNABLE_VOWEL_KEYS)
        bk_labels = ["None"] + [key_to_short_label(k) for k in ASSIGNABLE_VOWEL_KEYS]
        self._break_key_dropdown = Gtk.DropDown(model=Gtk.StringList.new(bk_labels))
        self._break_key_dropdown.set_valign(Gtk.Align.CENTER)
        self._break_key_dropdown.connect(
            "notify::selected", lambda dd, _pspec: self._on_break_key_changed(dd)
        )
        bk_flow.append(self._break_key_dropdown)
        card.append(bk_flow)

        bk_note = Gtk.Label(
            label="Press it after t to get ት before s instead of ፀ.",
            halign=Gtk.Align.START,
        )
        bk_note.add_css_class("dim-label")
        bk_note.set_wrap(True)
        card.append(bk_note)

        self._refresh_consonant_sequences_card()
        return card

    def _refresh_consonant_sequences_card(self) -> None:
        if not hasattr(self, "_cseq_rows_box"):
            return
        self._updating_cseq_ui = True
        try:
            while child := self._cseq_rows_box.get_first_child():
                self._cseq_rows_box.remove(child)

            cseqs = self.v2_session.get_consonant_sequences()
            if not cseqs:
                empty_lbl = Gtk.Label(
                    label="No consonant sequences configured.",
                    halign=Gtk.Align.START,
                )
                empty_lbl.add_css_class("dim-label")
                empty_lbl.set_wrap(True)
                self._cseq_rows_box.append(empty_lbl)
            else:
                for idx, entry in enumerate(cseqs):
                    keys = entry["keys"]
                    t_key = entry["target"]["key"]
                    t_layer = entry["target"]["layer"]
                    fam = self.v2_session.get_entry(t_layer, t_key)
                    fam_char = fam[0] if isinstance(fam, list) and fam else "?"
                    seq_txt = " + ".join(key_to_typing_char(k) for k in keys)

                    row_flow = Gtk.FlowBox()
                    row_flow.set_selection_mode(Gtk.SelectionMode.NONE)
                    row_flow.set_max_children_per_line(2)
                    row_flow.set_min_children_per_line(1)
                    row_flow.set_column_spacing(8)
                    row_flow.set_row_spacing(4)
                    row_flow.set_hexpand(True)

                    lbl_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
                    lbl_box.set_valign(Gtk.Align.CENTER)
                    lbl_box.set_hexpand(True)
                    lbl_pre = Gtk.Label(label=f"{seq_txt} → ", halign=Gtk.Align.START)
                    lbl_eth = Gtk.Label(label=fam_char, halign=Gtk.Align.START)
                    lbl_eth.add_css_class("ethiopic")
                    lbl_suf = Gtk.Label(label=" family", halign=Gtk.Align.START)
                    lbl_suf.add_css_class("dim-label")
                    lbl_box.append(lbl_pre)
                    lbl_box.append(lbl_eth)
                    lbl_box.append(lbl_suf)
                    row_flow.append(lbl_box)

                    btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                    btn_box.set_valign(Gtk.Align.CENTER)
                    btn_box.set_halign(Gtk.Align.END)

                    btn_edit = Gtk.Button(label="Edit")
                    btn_edit.connect(
                        "clicked",
                        lambda _b, i=idx: self._open_consonant_sequence_dialog(i),
                    )
                    btn_rm = Gtk.Button(label="Remove")
                    btn_rm.add_css_class("destructive-soft")
                    btn_rm.connect(
                        "clicked",
                        lambda _b, i=idx: self._on_remove_consonant_sequence(i),
                    )
                    btn_box.append(btn_edit)
                    btn_box.append(btn_rm)
                    row_flow.append(btn_box)

                    self._cseq_rows_box.append(row_flow)

            bk = self.v2_session.get_break_key()
            target_bk = bk if bk in self._break_key_options else NONE_SENTINEL
            self._break_key_dropdown.set_selected(self._break_key_options.index(target_bk))
        finally:
            self._updating_cseq_ui = False

    def _on_break_key_changed(self, dd: Gtk.DropDown) -> None:
        if getattr(self, "_updating_cseq_ui", False):
            return
        idx = dd.get_selected()
        if idx < 0 or idx >= len(self._break_key_options):
            return
        val = self._break_key_options[idx]
        key = None if val == NONE_SENTINEL else val
        ok, msg = self.v2_session.set_break_key(key)
        if ok:
            self._v2_refresh_all()
        else:
            self._show_banner(msg, is_error=True)
            self._refresh_consonant_sequences_card()

    def _on_remove_consonant_sequence(self, index: int) -> None:
        ok, msg = self.v2_session.remove_consonant_sequence(index)
        if ok:
            self._v2_refresh_all()
        else:
            self._show_banner(msg, is_error=True)

    def _on_reset_consonant_sequences_clicked(self) -> None:
        self.v2_session.reset_consonant_sequences()
        self._v2_refresh_all()
        self._show_banner(
            "Consonant sequences and break key reset to default. Click Save to apply.",
            is_error=False,
        )

    def _open_consonant_sequence_dialog(self, edit_index: int | None = None) -> None:
        base_fams = self.v2_session.get_family_keys_for_layer("base")
        if not base_fams:
            self._show_banner("No consonant families found on the Normal layer.", is_error=True)
            return

        win = self.get_root() if hasattr(self, "get_root") else None
        parent_win = win if isinstance(win, Gtk.Window) else None
        is_edit = edit_index is not None
        title = "Edit sequence" if is_edit else "Add sequence"

        if HAS_ADW:
            dialog: Gtk.Window = Adw.Window(
                title=title,
                modal=True,
                transient_for=parent_win,
                default_width=380,
                resizable=True,
            )
        else:
            dialog = Gtk.Window(
                title=title,
                modal=True,
                transient_for=parent_win,
                default_width=380,
                resizable=True,
            )

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        if HAS_ADW:
            hb = Adw.HeaderBar()
            outer.append(hb)

        body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        body.set_margin_top(16)
        body.set_margin_bottom(16)
        body.set_margin_start(16)
        body.set_margin_end(16)

        base_keys = [k for k, _ in base_fams]
        base_labels = [f"{key_to_short_label(k)} ({ch})" for k, ch in base_fams]
        opt3_keys = [NONE_SENTINEL] + base_keys
        opt3_labels = ["None"] + base_labels

        keys_lbl = Gtk.Label(label="Keys (Normal layer)", halign=Gtk.Align.START)
        keys_lbl.add_css_class("heading")
        body.append(keys_lbl)

        dd1 = Gtk.DropDown(model=Gtk.StringList.new(base_labels))
        dd2 = Gtk.DropDown(model=Gtk.StringList.new(base_labels))
        dd3 = Gtk.DropDown(model=Gtk.StringList.new(opt3_labels))

        keys_flow = Gtk.FlowBox()
        keys_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        keys_flow.set_max_children_per_line(3)
        keys_flow.set_min_children_per_line(1)
        keys_flow.set_column_spacing(6)
        keys_flow.set_row_spacing(6)
        keys_flow.append(dd1)
        keys_flow.append(dd2)
        keys_flow.append(dd3)
        body.append(keys_flow)

        tgt_lbl = Gtk.Label(label="Target family", halign=Gtk.Align.START)
        tgt_lbl.add_css_class("heading")
        body.append(tgt_lbl)

        layer_dd = Gtk.DropDown(model=Gtk.StringList.new(["Normal", "Shift"]))
        target_dd = Gtk.DropDown()
        target_keys_ref: list[str] = []

        tgt_flow = Gtk.FlowBox()
        tgt_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        tgt_flow.set_max_children_per_line(2)
        tgt_flow.set_min_children_per_line(1)
        tgt_flow.set_column_spacing(6)
        tgt_flow.set_row_spacing(6)
        tgt_flow.append(layer_dd)
        tgt_flow.append(target_dd)
        body.append(tgt_flow)

        ex_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        ex_latin = Gtk.Label(label="", halign=Gtk.Align.START)
        ex_latin.add_css_class("dim-label")
        ex_eth = Gtk.Label(label="", halign=Gtk.Align.START)
        ex_eth.add_css_class("ethiopic")
        ex_box.append(ex_latin)
        ex_box.append(ex_eth)
        body.append(ex_box)

        err_lbl = Gtk.Label(label="", halign=Gtk.Align.START, visible=False)
        err_lbl.add_css_class("error")
        err_lbl.set_wrap(True)
        body.append(err_lbl)

        def populate_target_dd(prefer_key: str | None = None) -> None:
            layer = "base" if layer_dd.get_selected() == 0 else "shift"
            fams = self.v2_session.get_family_keys_for_layer(layer)
            target_keys_ref.clear()
            target_keys_ref.extend(k for k, _ in fams)
            t_labels = [f"{key_to_short_label(k)} ({ch})" for k, ch in fams]
            target_dd.set_model(Gtk.StringList.new(t_labels))
            if prefer_key and prefer_key in target_keys_ref:
                target_dd.set_selected(target_keys_ref.index(prefer_key))
            elif target_keys_ref:
                target_dd.set_selected(0)

        def update_example() -> None:
            i1 = dd1.get_selected()
            i2 = dd2.get_selected()
            i3 = dd3.get_selected()
            seq = []
            if 0 <= i1 < len(base_keys):
                seq.append(base_keys[i1])
            if 0 <= i2 < len(base_keys):
                seq.append(base_keys[i2])
            if 0 < i3 < len(opt3_keys):
                seq.append(opt3_keys[i3])

            t_idx = target_dd.get_selected()
            layer = "base" if layer_dd.get_selected() == 0 else "shift"
            t_key = target_keys_ref[t_idx] if 0 <= t_idx < len(target_keys_ref) else None
            fam = self.v2_session.get_entry(layer, t_key) if t_key else None
            vseqs = self.v2_session.get_vowel_sequences()
            v1 = vseqs.get(1)

            if isinstance(fam, list) and len(fam) >= 7 and seq:
                if v1:
                    parts = [key_to_typing_char(k) for k in seq] + [
                        key_to_typing_char(k) for k in v1
                    ]
                    ex_latin.set_text("Example: " + " + ".join(parts) + " =")
                    ex_eth.set_text(fam[0])
                else:
                    parts = [key_to_typing_char(k) for k in seq]
                    ex_latin.set_text("Example: " + " + ".join(parts) + " =")
                    ex_eth.set_text(fam[5])
            else:
                ex_latin.set_text("")
                ex_eth.set_text("")

        # Pre-fill for Edit or defaults for Add
        cseqs = self.v2_session.get_consonant_sequences()
        if is_edit and 0 <= edit_index < len(cseqs):
            curr = cseqs[edit_index]
            ckeys = curr["keys"]
            if len(ckeys) >= 1 and ckeys[0] in base_keys:
                dd1.set_selected(base_keys.index(ckeys[0]))
            if len(ckeys) >= 2 and ckeys[1] in base_keys:
                dd2.set_selected(base_keys.index(ckeys[1]))
            if len(ckeys) == 3 and ckeys[2] in opt3_keys:
                dd3.set_selected(opt3_keys.index(ckeys[2]))
            layer_dd.set_selected(0 if curr["target"]["layer"] == "base" else 1)
            populate_target_dd(prefer_key=curr["target"]["key"])
        else:
            layer_dd.set_selected(0)
            populate_target_dd()

        update_example()

        dd1.connect("notify::selected", lambda *_: update_example())
        dd2.connect("notify::selected", lambda *_: update_example())
        dd3.connect("notify::selected", lambda *_: update_example())
        layer_dd.connect(
            "notify::selected",
            lambda *_: (populate_target_dd(), update_example()),
        )
        target_dd.connect("notify::selected", lambda *_: update_example())

        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btn_row.set_halign(Gtk.Align.END)
        btn_cancel = Gtk.Button(label="Cancel")
        btn_cancel.connect("clicked", lambda _: dialog.close())
        btn_save = Gtk.Button(label="Save")
        btn_save.add_css_class("suggested-action")

        def on_save(_btn: Gtk.Button) -> None:
            i1 = dd1.get_selected()
            i2 = dd2.get_selected()
            i3 = dd3.get_selected()
            seq: list[str] = []
            if 0 <= i1 < len(base_keys):
                seq.append(base_keys[i1])
            if 0 <= i2 < len(base_keys):
                seq.append(base_keys[i2])
            if 0 < i3 < len(opt3_keys):
                seq.append(opt3_keys[i3])

            t_idx = target_dd.get_selected()
            layer = "base" if layer_dd.get_selected() == 0 else "shift"
            if not (0 <= t_idx < len(target_keys_ref)):
                err_lbl.set_text("Pick a target family.")
                err_lbl.set_visible(True)
                return
            t_key = target_keys_ref[t_idx]

            if is_edit:
                ok, msg = self.v2_session.update_consonant_sequence(
                    edit_index, seq, t_key, layer
                )
            else:
                ok, msg = self.v2_session.add_consonant_sequence(seq, t_key, layer)

            if ok:
                dialog.close()
                self._v2_refresh_all()
            else:
                err_lbl.set_text(msg)
                err_lbl.set_visible(True)

        btn_save.connect("clicked", on_save)
        btn_row.append(btn_cancel)
        btn_row.append(btn_save)
        body.append(btn_row)

        outer.append(body)
        if HAS_ADW and hasattr(dialog, "set_content"):
            dialog.set_content(outer)
        else:
            dialog.set_child(outer)
        dialog.present()

    def _v2_update_button_states(self) -> None:
        is_dirty = self.v2_session.is_dirty
        self.btn_save.set_sensitive(is_dirty)
        self.btn_discard.set_sensitive(is_dirty)
        if hasattr(self, "unsaved_indicator"):
            self.unsaved_indicator.set_visible(is_dirty)
        if hasattr(self, "save_bar_revealer"):
            self.save_bar_revealer.set_reveal_child(is_dirty)
            self.bar_btn_save.set_sensitive(is_dirty)
            self.bar_btn_discard.set_sensitive(is_dirty)
            if is_dirty and hasattr(self, "save_fallback_toast"):
                self.save_fallback_toast.set_visible(False)

    def _v2_update_duplicates(self) -> None:
        dups = self.v2_session.duplicate_report()
        if dups:
            self.dup_warning_banner.set_text("Warning: " + "\n".join(dups))
            self.dup_warning_banner.set_visible(True)
        else:
            self.dup_warning_banner.set_visible(False)

    def _show_banner(self, text: str, is_error: bool = False) -> None:
        self.status_banner.set_text(text)
        if is_error:
            self.status_banner.remove_css_class("accent")
            self.status_banner.add_css_class("error")
        else:
            self.status_banner.remove_css_class("error")
            self.status_banner.add_css_class("accent")
        self.status_banner.set_visible(True)

    def prompt_unsaved_changes(
        self, parent_window: Gtk.Window, on_discard: Callable[[], None]
    ) -> None:
        """Show Save / Discard / Cancel dialog when leaving with unsaved edits."""
        def _save_and_continue() -> None:
            self._on_v2_save_clicked()
            if not self.has_unsaved_changes():
                on_discard()

        if HAS_ADW and hasattr(Adw, "AlertDialog"):
            dialog = Adw.AlertDialog(
                heading="Unsaved Changes",
                body="You have unsaved changes in Key Assignments. Save before leaving?",
            )
            dialog.add_response("cancel", "Cancel")
            dialog.add_response("discard", "Discard")
            dialog.add_response("save", "Save")
            dialog.set_response_appearance("discard", Adw.ResponseAppearance.DESTRUCTIVE)
            dialog.set_response_appearance("save", Adw.ResponseAppearance.SUGGESTED)
            dialog.set_default_response("cancel")
            dialog.set_close_response("cancel")

            def on_response(_dialog: Adw.AlertDialog, response: str) -> None:
                if response == "save":
                    _save_and_continue()
                elif response == "discard":
                    self.discard_changes()
                    on_discard()

            dialog.connect("response", on_response)
            dialog.present(parent_window)
        elif hasattr(Gtk, "AlertDialog"):
            alert = Gtk.AlertDialog(
                message="Unsaved Changes",
                detail="You have unsaved changes in Key Assignments. Save before leaving?",
                buttons=["Cancel", "Discard", "Save"],
                cancel_button=0,
                default_button=0,
            )

            def on_alert_finish(_alert: Gtk.AlertDialog, result: Any) -> None:
                try:
                    idx = alert.choose_finish(result)
                    if idx == 2:
                        _save_and_continue()
                    elif idx == 1:
                        self.discard_changes()
                        on_discard()
                except Exception:
                    pass

            alert.choose(parent_window, None, on_alert_finish)
        else:
            self.discard_changes()
            on_discard()
