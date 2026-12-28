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

from geezkey.app.sequence_editor import SequenceEditor, mapping_list, mapping_row, section_heading, spelling
from geezkey.app.typing_rules_card import TypingRulesCard
from geezkey.app.layout_page import KEYBOARD_LAYOUT_DEFINITION, build_keyboard_rows
from geezkey.app.letter_picker_dialog import (
    DirectEntryPickerDialog,
    FamilyPickerDialog,
    SingleLetterPickerDialog,
)
from geezkey.core.config_manager import ConfigManager
from geezkey.core.labialized import family_with_ua, ua_available
from geezkey.core.standalone_tables import STANDALONE_FORMS
from geezkey.core.typing_rules import KEYS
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
    scale = max(1.0, unit_width / 44.0)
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


def is_save_shortcut(keyval: int, state: int) -> bool:
    modifiers = state & Gtk.accelerator_get_default_mod_mask()
    return modifiers == Gdk.ModifierType.CONTROL_MASK and keyval in (Gdk.KEY_s, Gdk.KEY_S)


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

        self._load_session_and_build()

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
        self._narrow = is_narrow
        if hasattr(self, "tabs"):
            self.tabs.set_visible(not is_narrow)
            self.section_picker.set_visible(is_narrow)
            self.header_box.set_orientation(
                Gtk.Orientation.VERTICAL if is_narrow else Gtk.Orientation.HORIZONTAL
            )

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
        self.set_narrow_mode(getattr(self, "_narrow", False))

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

        previous = getattr(self, "_section", "keys")
        self.sections = Gtk.Stack(hhomogeneous=False, vhomogeneous=False)
        self.tabs = Gtk.StackSwitcher(stack=self.sections, halign=Gtk.Align.CENTER)
        self.section_picker = Gtk.DropDown(visible=False)
        navigation = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, margin_top=10,
                             margin_bottom=10, margin_start=16, margin_end=16)
        navigation.append(self.tabs)
        navigation.append(self.section_picker)
        self.append(navigation)

        keys = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.header_box = Gtk.Box(spacing=8)
        self.header_box.append(Gtk.Label(label=layout_name, xalign=0, hexpand=True,
                                         wrap=True, css_classes=["heading"]))
        self.btn_flow = Gtk.Box(spacing=6, valign=Gtk.Align.CENTER)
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
        # 2. Duplicate warning banner
        self.dup_warning_banner = Gtk.Label(visible=False, halign=Gtk.Align.START)
        self.dup_warning_banner.add_css_class("warning")
        self.dup_warning_banner.set_wrap(True)
        content_box.append(self.dup_warning_banner)

        # 3. Status / feedback banner
        self.status_banner = Gtk.Label(visible=False, halign=Gtk.Align.START)
        self.status_banner.set_wrap(True)
        content_box.append(self.status_banner)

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
        self.btn_flow.append(toggle_box)
        self.btn_flow.append(self.btn_menu)
        self.header_box.append(self.btn_flow)
        keys.append(self.header_box)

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
        keys.append(self.chart_scroller)
        keys.append(legend_box)
        self.v2_edit_panel = self._build_v2_edit_panel()
        keys.append(self.v2_edit_panel)

        self.typing_rules_card = TypingRulesCard(self.v2_session, self._v2_refresh_all)
        self.vowel_keys_card = self._build_vowel_keys_card()
        self.consonant_sequences_card = self._build_consonant_sequences_card()
        pages = [
            ("keys", "Keys", keys),
            ("rules", "Typing rules", self.typing_rules_card),
            ("vowels", "Vowels", self.vowel_keys_card),
            ("consonants", "Consonants", self.consonant_sequences_card),
        ]
        for name, title, widget in pages:
            if name != "keys" and HAS_ADW:
                widget = Adw.Clamp(child=widget, maximum_size=720, tightening_threshold=500)
            self.sections.add_titled(widget, name, title)
        self.section_picker.set_model(Gtk.StringList.new([title for _, title, _ in pages]))
        self.section_picker.connect("notify::selected", lambda picker, _:
                                    self.sections.set_visible_child_name(pages[picker.get_selected()][0]))

        def section_changed(stack, _):
            self.status_banner.set_visible(False)
            self._section = stack.get_visible_child_name()
            self.section_picker.set_selected([p[0] for p in pages].index(self._section))
            self.v2_scrolled.get_vadjustment().set_value(0)

        self.sections.connect("notify::visible-child-name", section_changed)
        self.sections.set_visible_child_name(previous)
        content_box.append(self.sections)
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
        if not hasattr(self, "_save_controller"):
            self._save_controller = Gtk.EventControllerKey()
            self._save_controller.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            self._save_controller.connect("key-pressed", self._on_page_key_pressed)
            self.add_controller(self._save_controller)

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
        self.v2_subtitle_box.set_hexpand(True)
        self.v2_subtitle_box.set_halign(Gtk.Align.END)
        editor_header.append(self.v2_subtitle_box)

        # Family forms row
        self.v2_forms_box = Gtk.FlowBox()
        self.v2_forms_box.set_selection_mode(Gtk.SelectionMode.NONE)
        self.v2_forms_box.set_max_children_per_line(8)
        self.v2_forms_box.set_min_children_per_line(1)
        self.v2_forms_box.set_column_spacing(8)
        self.v2_forms_box.set_row_spacing(8)
        self.v2_forms_box.set_homogeneous(True)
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

        # "Change family…" button (indigo)
        self.btn_replace_family = Gtk.Button(label="Change family…")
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

        # "Reset key" button (plain)
        self.btn_reset_key = Gtk.Button(label="Reset key")
        self.btn_reset_key.connect("clicked", lambda _: self._on_v2_reset_key_clicked())
        self.v2_actions_box.append(self.btn_reset_key)

        self.v2_editor_container.append(self.v2_actions_box)

        self.rule_hint = Gtk.Label(xalign=0, wrap=True, visible=False)
        self.rule_hint.add_css_class("accent")
        self.v2_editor_container.append(self.rule_hint)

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
                lbl_amharic.set_text(char_val)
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
            if self.sections.get_visible_child_name() == "keys":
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

        symbol = KEYS.get((evdev_name, self._current_layer == "shift"))
        related = [f"{seq} → {out}" for seq, out in self.v2_session.get_typing_rules().items()
                   if symbol and seq.startswith(symbol)]
        self.rule_hint.set_visible(bool(related))
        if related:
            self.rule_hint.set_text(
                "Typing rules take priority for these spellings. " + " · ".join(related)
            )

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

            forms = family_with_ua(entry)
            if ua_available(self.v2_session.get_vowel_sequences()):
                shortcuts.append(f"{short_lbl.lower()}+u+a")
                if len(forms) == 7:
                    forms = [*forms, "＋"]
            elif len(entry) == 8:
                shortcuts.append("Inactive")
            else:
                forms = entry

            for idx, ch in enumerate(forms):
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
                if form_idx == 8:
                    btn.set_tooltip_text(
                        "Edit the ua form" if sc_text != "Inactive"
                        else "The current vowel combinations override ua"
                    )
                btn.connect(
                    "clicked",
                    lambda _, fi=form_idx: self._on_v2_open_single_letter_picker(
                        evdev_name, fi, family_with_ua(entry)
                    ),
                )
                self.v2_forms_box.append(btn)

            self.btn_replace_family.set_label("Change family…")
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
        def do_reset() -> None:
            self.v2_session.reset_all()
            self._v2_refresh_all()
            msg = decide_reset_status_message("reset_all", self.v2_session.is_dirty)
            self._show_banner(msg, is_error=False)

        self._confirm_reset(
            "Reset all assignments?",
            "This restores the entire layout, including both layers and all typing rules.",
            do_reset,
        )

    def _confirm_reset(self, title: str, detail: str, do_reset: Callable[[], None]) -> None:
        win = self.get_root() if hasattr(self, "get_root") else None
        parent_win = win if isinstance(win, Gtk.Window) else None

        if HAS_ADW and hasattr(Adw, "AlertDialog"):
            dialog = Adw.AlertDialog(
                heading=title,
                body=detail,
            )
            dialog.add_response("cancel", "Cancel")
            dialog.add_response("reset", "Reset")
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
                message=title,
                detail=detail,
                buttons=["Cancel", "Reset"],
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

        flow = Gtk.Box(spacing=8)
        self.bar_unsaved_lbl = Gtk.Label(label="● Unsaved changes", halign=Gtk.Align.START)
        self.bar_unsaved_lbl.add_css_class("unsaved-indicator")
        self.bar_unsaved_lbl.set_hexpand(True)
        flow.append(self.bar_unsaved_lbl)

        self.bar_btn_discard = Gtk.Button(label="Discard")
        self.bar_btn_discard.set_sensitive(self.v2_session.is_dirty)
        self.bar_btn_discard.connect("clicked", lambda _: self.discard_changes())
        flow.append(self.bar_btn_discard)

        self.bar_btn_save = Gtk.Button(label="Save")
        self.bar_btn_save.add_css_class("suggested-action")
        self.bar_btn_save.set_tooltip_text("Save changes (Ctrl+S)")
        self.bar_btn_save.set_sensitive(self.v2_session.is_dirty)
        self.bar_btn_save.connect("clicked", lambda _: self._on_v2_save_clicked())
        flow.append(self.bar_btn_save)

        self.bar_unsaved_lbl.set_wrap(True)
        self.btn_save = self.bar_btn_save
        self.btn_discard = self.bar_btn_discard
        self.unsaved_indicator = self.bar_unsaved_lbl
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
        if is_save_shortcut(keyval, state):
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
                lbl_amharic.set_text(char_val)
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
        if hasattr(self, "typing_rules_card"):
            self.typing_rules_card.refresh()
        self._refresh_vowel_keys_card()
        self._refresh_consonant_sequences_card()
        self._v2_update_button_states()
        self._v2_update_duplicates()


    def _build_vowel_keys_card(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.vowel_action = Gtk.Button(valign=Gtk.Align.CENTER)
        self.vowel_action.connect("clicked", self._vowel_action_clicked)
        box.append(section_heading("Vowel keys", self.vowel_action))
        self.vowel_mode = Gtk.DropDown.new_from_strings(
            ["After a consonant", "Standalone vowels", "Shift vowels"]
        )
        box.append(self.vowel_mode)
        self.vowel_hint = Gtk.Label(xalign=0, wrap=True, css_classes=["dim-label"])
        box.append(self.vowel_hint)
        self.vowel_list = mapping_list()
        box.append(self.vowel_list)
        self.vowel_mode.connect("notify::selected", lambda *_: self._refresh_vowel_keys_card())
        self._refresh_vowel_keys_card()
        return box

    def _vowel_action_clicked(self, _button):
        if self._vowel_table_mode == "consonants":
            self._confirm_reset(
                "Reset all vowels?",
                "This restores all three vowel tables and clears any Normal layer assignments "
                "on the default vowel keys.",
                self._on_reset_vowel_keys_clicked,
            )
        elif self.v2_session.get_standalone_table(self._vowel_table_mode):
            self._on_change_standalone_family_clicked()
        else:
            self._on_add_standalone_table_clicked()

    def _refresh_vowel_keys_card(self):
        mode = ("consonants", "normal", "shift")[self.vowel_mode.get_selected()]
        self._vowel_table_mode = mode
        while row := self.vowel_list.get_first_child():
            self.vowel_list.remove(row)
        self.vowel_list.set_visible(True)
        if mode == "consonants":
            self.vowel_action.set_label("Reset vowels")
            self.vowel_hint.set_text("Choose a form to change its ending. Form 6 uses the consonant alone.")
            prefix, family = self.v2_session.get_vowel_example_consonant() or ("", [])
            sequences = self.v2_session.get_vowel_sequences()
            forms = EDITABLE_VOWEL_FORMS
        else:
            table = self.v2_session.get_standalone_table(mode)
            if not table:
                self.vowel_action.set_label("Add vowels")
                self.vowel_hint.set_text("Add a vowel family to type vowels on their own.")
                self.vowel_list.set_visible(False)
                return
            self.vowel_action.set_label("Change family…")
            prefix = "Shift + " if mode == "shift" else ""
            self.vowel_hint.set_text("Hold Shift while typing each key." if prefix else
                                     "Use these keys to type a vowel on its own.")
            family = table["family"]
            sequences = {int(k): v for k, v in table["sequences"].items()}
            forms = STANDALONE_FORMS
        for form in forms:
            seq = spelling(sequences.get(form, []))
            glyph = family[form - 1] if len(family) >= form else ""
            example = prefix + seq if seq else "Unassigned"
            title = f"Form {form}"
            if mode == "consonants" and seq:
                title += f"   ·   {seq}"
            row = mapping_row(glyph, title, example, lambda f=form, s=seq, g=glyph:
                              SequenceEditor.vowel(self, mode, f, s, prefix, g).present())
            self.vowel_list.append(row)

    def _jump_to_vowel_row(self, form_num: int) -> None:
        self.vowel_mode.set_selected(0)
        self.sections.set_visible_child_name("vowels")
        for index, form in enumerate(EDITABLE_VOWEL_FORMS):
            row = self.vowel_list.get_row_at_index(index)
            if form == form_num:
                row.add_css_class("assignment-highlight")
                row.grab_focus()
            else:
                row.remove_css_class("assignment-highlight")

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

    def _on_reset_vowel_keys_clicked(self) -> None:
        ok, message = self.v2_session.reset_vowel_keys()
        if not ok:
            self._show_banner(message, is_error=True)
            return
        self._v2_refresh_all()
        self._show_banner(
            "Vowel keys reset to default. Click Save to apply.",
            is_error=False,
        )


    def _build_consonant_sequences_card(self) -> Gtk.Widget:
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        add = Gtk.Button(label="Add sequence", css_classes=["suggested-action"])
        add.connect("clicked", lambda _: SequenceEditor.consonant(self).present())
        box.append(section_heading("Consonant sequences", add))
        box.append(Gtk.Label(label="Type two or three keys to select a family, then add a vowel.",
                             xalign=0, wrap=True, css_classes=["dim-label"]))
        self.cseq_list = mapping_list()
        box.append(self.cseq_list)
        self._break_key_options = [NONE_SENTINEL, *ASSIGNABLE_VOWEL_KEYS]
        self.break_picker = Gtk.DropDown.new_from_strings(
            ["None"] + [key_to_short_label(k) for k in ASSIGNABLE_VOWEL_KEYS])
        self.break_picker.set_valign(Gtk.Align.CENTER)
        self.break_picker.connect("notify::selected", lambda dd, _: self._on_break_key_changed(dd))
        separator = Gtk.Box(spacing=12, css_classes=["editor-card"])
        help_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, hexpand=True)
        help_box.append(Gtk.Label(label="Break key", xalign=0, css_classes=["heading"]))
        help_box.append(Gtk.Label(label="Press between keys to type them separately.",
                                  xalign=0, wrap=True, css_classes=["dim-label"]))
        separator.append(help_box)
        separator.append(self.break_picker)
        box.append(separator)
        reset = Gtk.Button(label="Reset sequences and break key", halign=Gtk.Align.START,
                           css_classes=["flat"])
        reset.connect("clicked", lambda _: self._confirm_reset(
            "Reset consonant sequences?",
            "This replaces all consonant sequences and the break key with their defaults.",
            self._on_reset_consonant_sequences_clicked,
        ))
        box.append(reset)
        self._refresh_consonant_sequences_card()
        return box

    def _refresh_consonant_sequences_card(self):
        while row := self.cseq_list.get_first_child():
            self.cseq_list.remove(row)
        entries = self.v2_session.get_consonant_sequences()
        self.cseq_list.set_visible(bool(entries))
        for index, entry in enumerate(entries):
            target = entry["target"]
            family = self.v2_session.get_entry(target["layer"], target["key"])
            glyph = family[0] if isinstance(family, list) and family else "?"
            label = ("Shift + " if target["layer"] == "shift" else "") + key_to_short_label(target["key"])
            remove = Gtk.Button(label="Remove", valign=Gtk.Align.CENTER, css_classes=["destructive-soft"])
            remove.connect("clicked", lambda _, i=index: self._on_remove_consonant_sequence(i))
            self.cseq_list.append(mapping_row(
                glyph, spelling(entry["keys"]), f"{label} family",
                lambda i=index: SequenceEditor.consonant(self, i).present(), remove))
        self._updating_cseq_ui = True
        key = self.v2_session.get_break_key()
        self.break_picker.set_selected(self._break_key_options.index(key) if key in self._break_key_options else 0)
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
        ok, msg = self.v2_session.reset_consonant_sequences()
        if not ok:
            self._show_banner(msg, is_error=True)
            return
        self._v2_refresh_all()
        self._show_banner(
            "Consonant sequences and break key reset to default. Click Save to apply.",
            is_error=False,
        )

    def _v2_update_button_states(self) -> None:
        is_dirty = self.v2_session.is_dirty
        self.btn_save.set_sensitive(is_dirty)
        self.btn_discard.set_sensitive(is_dirty)
        if hasattr(self, "unsaved_indicator"):
            self.unsaved_indicator.set_visible(is_dirty)
        if hasattr(self, "save_bar_revealer"):
            self.save_bar_revealer.set_reveal_child(is_dirty)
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
