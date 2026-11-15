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

from gi.repository import GLib, Gtk

from geezkey.app.layout_page import KEYBOARD_LAYOUT_DEFINITION, build_keyboard_rows
from geezkey.app.letter_picker_dialog import (
    DirectEntryPickerDialog,
    FamilyPickerDialog,
    SingleLetterPickerDialog,
)
from geezkey.core.config_manager import ConfigManager
from geezkey.core.v2_editor import (
    V2LayoutEditSession,
    decide_reset_status_message,
)
from geezkey.core.validation import ALLOWED_KEYS, ALLOWED_LAYERS, validate_layout

logger = logging.getLogger(__name__)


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

        self._load_session_and_build()

    def _load_session_and_build(self) -> None:
        layout_data, _ = self.config_manager.load_layout(self.layout_key)
        self.is_v2 = (layout_data.get("schema_version") == 2)

        if self.is_v2:
            self.v2_session = V2LayoutEditSession(layout_data)
        else:
            self.session = LayoutEditSession(layout_data)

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
        if getattr(self, "is_v2", False):
            if hasattr(self, "v2_session") and self.v2_session:
                return self.v2_session.is_dirty
            return False
        if hasattr(self, "session") and self.session:
            return self.session.has_unsaved_changes()
        return False

    def discard_changes(self) -> None:
        """Discard in-memory changes and refresh view."""
        if getattr(self, "is_v2", False):
            if hasattr(self, "v2_session") and self.v2_session:
                self.v2_session.discard_changes()
                self._v2_refresh_all()
                self._show_banner("Changes discarded.", is_error=False)
            return

        self.session.discard_changes()
        self._refresh_keyboard_view()
        self._update_button_states()
        if self._selected_key_data:
            self._populate_edit_panel(self._selected_key_data["evdev_name"])
        self._show_banner("Changes discarded.", is_error=False)

    def _build_ui(self) -> None:
        if self.is_v2:
            if not HAS_ADW:
                fallback_label = Gtk.Label(label="This editor needs libadwaita")
                fallback_label.set_halign(Gtk.Align.CENTER)
                fallback_label.set_valign(Gtk.Align.CENTER)
                fallback_label.set_vexpand(True)
                fallback_label.set_hexpand(True)
                self.append(fallback_label)
                return
            self._build_v2_ui()
        else:
            self._build_v1_ui()

    # =========================================================================
    # V2 UI Implementation (Libadwaita)
    # =========================================================================

    def _build_v2_ui(self) -> None:
        layout_dict = self.v2_session.to_layout_dict()
        layout_name = layout_dict.get("name", self.layout_key)

        # ScrolledWindow fallback for very small displays
        self.v2_scrolled = Gtk.ScrolledWindow()
        self.v2_scrolled.set_vexpand(True)
        self.v2_scrolled.set_hexpand(True)
        self.v2_scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        content_box.set_margin_top(4)
        content_box.set_margin_bottom(4)
        content_box.set_margin_start(4)
        content_box.set_margin_end(4)

        # 1. Action header
        header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)

        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title_box.set_hexpand(True)

        title_label = Gtk.Label(label="Key Assignments", halign=Gtk.Align.START)
        title_label.add_css_class("title-2")
        title_box.append(title_label)

        sub_label = Gtk.Label(
            label=f"Editing: {layout_name} ({self.layout_key}) — Vowel Mode",
            halign=Gtk.Align.START,
        )
        sub_label.add_css_class("dim-label")
        title_box.append(sub_label)

        header_box.append(title_box)

        # Discard button (sensitive only when session is dirty)
        self.btn_discard = Gtk.Button(label="Discard Changes")
        self.btn_discard.set_sensitive(self.v2_session.is_dirty)
        self.btn_discard.connect("clicked", lambda _: self.discard_changes())
        header_box.append(self.btn_discard)

        # Reset all to default button
        self.btn_reset_all = Gtk.Button(label="Reset all to default")
        self.btn_reset_all.connect("clicked", lambda _: self._on_v2_reset_all_clicked())
        header_box.append(self.btn_reset_all)

        # Save button (sensitive only when session is dirty)
        self.btn_save = Gtk.Button(label="Save")
        self.btn_save.add_css_class("suggested-action")
        self.btn_save.set_sensitive(self.v2_session.is_dirty)
        self.btn_save.connect("clicked", lambda _: self._on_v2_save_clicked())
        header_box.append(self.btn_save)

        content_box.append(header_box)

        # 2. Vowel note banner
        vowel_note = Gtk.Label(
            label="Note: Vowel keys (A, U, I, E, O) are fixed for vowel-combination typing and not editable in this version.",
            halign=Gtk.Align.START,
        )
        vowel_note.add_css_class("dim-label")
        content_box.append(vowel_note)

        # 3. Duplicate warning banner
        self.dup_warning_banner = Gtk.Label(visible=False, halign=Gtk.Align.START)
        self.dup_warning_banner.add_css_class("warning")
        content_box.append(self.dup_warning_banner)

        # 4. Status / feedback banner
        self.status_banner = Gtk.Label(visible=False, halign=Gtk.Align.START)
        content_box.append(self.status_banner)

        # 5. Layer switcher (Normal / Shift)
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
            self._current_layer = "shift" if self.btn_layer_shift.get_active() else "base"
            self._v2_refresh_keyboard_view()
            if self._v2_selected_key:
                self._v2_populate_edit_panel(self._v2_selected_key)

        self.btn_layer_normal.connect("toggled", on_layer_toggled)
        toggle_box.append(self.btn_layer_normal)
        toggle_box.append(self.btn_layer_shift)
        layer_box.append(toggle_box)
        content_box.append(layer_box)

        # 6. Visual keyboard (compact, pinned directly above edit panel)
        self.kb_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.kb_box.set_halign(Gtk.Align.CENTER)
        self.kb_box.set_valign(Gtk.Align.CENTER)
        self.kb_box.set_margin_top(2)
        self.kb_box.set_margin_bottom(2)

        self._v2_render_keyboard_keys()
        content_box.append(self.kb_box)

        # 7. Edit panel (pinned directly under keyboard in a fixed-height area)
        self.v2_edit_panel = self._build_v2_edit_panel()
        content_box.append(self.v2_edit_panel)

        self.v2_scrolled.set_child(content_box)
        self.append(self.v2_scrolled)

        self._v2_update_duplicates()
        self._v2_update_button_states()

    def _build_v2_edit_panel(self) -> Gtk.Widget:
        panel_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        panel_box.set_margin_top(4)
        panel_box.set_size_request(-1, 130)

        self.v2_placeholder = Gtk.Label(
            label="Click any key on the keyboard above to assign or edit its Ethiopic family or character.",
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
            vexpand=True,
            visible=True,
        )
        self.v2_placeholder.add_css_class("dim-label")
        panel_box.append(self.v2_placeholder)

        self.v2_editor_container = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=8, visible=False
        )

        self.v2_key_title = Gtk.Label(label="Selected Key", halign=Gtk.Align.START)
        self.v2_key_title.add_css_class("title-3")
        self.v2_editor_container.append(self.v2_key_title)

        self.v2_key_subtitle = Gtk.Label(label="", halign=Gtk.Align.START)
        self.v2_key_subtitle.add_css_class("dim-label")
        self.v2_editor_container.append(self.v2_key_subtitle)

        # Family 7 forms row
        self.v2_forms_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.v2_forms_box.set_halign(Gtk.Align.START)
        self.v2_editor_container.append(self.v2_forms_box)

        # Direct character display
        self.v2_direct_lbl = Gtk.Label(label="", halign=Gtk.Align.START, visible=False)
        self.v2_direct_lbl.add_css_class("title-3")
        self.v2_editor_container.append(self.v2_direct_lbl)

        # Action buttons row
        self.v2_actions_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.v2_actions_box.set_halign(Gtk.Align.START)

        # "Replace whole family" button
        self.btn_replace_family = Gtk.Button(label="Replace whole family")
        self.btn_replace_family.add_css_class("accent")
        self.btn_replace_family.connect("clicked", lambda _: self._on_v2_open_family_picker())
        self.v2_actions_box.append(self.btn_replace_family)

        # "Change" button for direct character
        self.btn_change_direct = Gtk.Button(label="Change")
        self.btn_change_direct.connect("clicked", lambda _: self._on_v2_open_direct_picker())
        self.v2_actions_box.append(self.btn_change_direct)

        # "Clear key" button
        self.btn_clear_key = Gtk.Button(label="Clear key")
        self.btn_clear_key.connect("clicked", lambda _: self._on_v2_clear_key_clicked())
        self.v2_actions_box.append(self.btn_clear_key)

        # "Reset key to default" button
        self.btn_reset_key = Gtk.Button(label="Reset key to default")
        self.btn_reset_key.connect("clicked", lambda _: self._on_v2_reset_key_clicked())
        self.v2_actions_box.append(self.btn_reset_key)

        self.v2_editor_container.append(self.v2_actions_box)
        panel_box.append(self.v2_editor_container)
        return panel_box

    def _v2_render_keyboard_keys(self) -> None:
        while child := self.kb_box.get_first_child():
            self.kb_box.remove(child)

        self._key_button_map.clear()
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
        btn.set_can_focus(False)

        if evdev_name and evdev_name in ALLOWED_KEYS:
            btn.set_sensitive(True)
            btn.connect("clicked", lambda _, k=evdev_name, l=label: self._v2_on_key_clicked(k, l))
        else:
            btn.set_sensitive(False)

        # Compact sizing for v2 view
        if label == "Space":
            btn.set_size_request(180, 38)
        elif label in ("Backspace", "Enter", "Shift"):
            btn.set_size_request(62, 38)
        elif label in ("Tab", "Caps"):
            btn.set_size_request(52, 38)
        elif label in ("Ctrl", "Alt", "Super"):
            btn.set_size_request(44, 38)
        else:
            btn.set_size_request(38, 38)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        content.set_valign(Gtk.Align.CENTER)
        content.set_halign(Gtk.Align.CENTER)

        lbl_latin = Gtk.Label()
        lbl_latin.set_markup(f"<span size='xx-small' alpha='65%'>{label}</span>")
        content.append(lbl_latin)

        lbl_amharic = Gtk.Label()
        char_val = ""
        if evdev_name:
            entry = self.v2_session.get_entry(self._current_layer, evdev_name)
            if isinstance(entry, list) and entry:
                char_val = entry[0]
            elif isinstance(entry, str):
                char_val = entry

        if char_val:
            lbl_amharic.set_markup(f"<span size='medium' weight='bold'>{char_val}</span>")
        else:
            lbl_amharic.set_text(" ")
        content.append(lbl_amharic)

        if evdev_name and not self.v2_session.is_editable_key(evdev_name):
            btn.add_css_class("flat")

        btn.set_child(content)
        return btn, lbl_latin, lbl_amharic

    def _v2_highlight_selected_key(self, selected_evdev: str | None) -> None:
        """Highlight the currently selected key on the visual keyboard."""
        for evdev_name, (btn, _, _) in self._key_button_map.items():
            if selected_evdev and evdev_name == selected_evdev:
                btn.add_css_class("suggested-action")
            else:
                btn.remove_css_class("suggested-action")

    def _scroll_edit_panel_into_view(self) -> None:
        """Ensure the edit panel is scrolled into view on smaller displays."""
        def _do_scroll() -> bool:
            if hasattr(self, "v2_scrolled") and self.v2_scrolled:
                v_adj = self.v2_scrolled.get_vadjustment()
                if v_adj:
                    upper = v_adj.get_upper()
                    page_size = v_adj.get_page_size()
                    if upper > page_size:
                        v_adj.set_value(upper - page_size)
            return False

        GLib.idle_add(_do_scroll)

    def _v2_on_key_clicked(self, evdev_name: str, label: str) -> None:
        self._v2_selected_key = evdev_name
        self._v2_highlight_selected_key(evdev_name)
        self._v2_populate_edit_panel(evdev_name, label)
        self._scroll_edit_panel_into_view()

    def _v2_populate_edit_panel(
        self, evdev_name: str, label: str | None = None
    ) -> None:
        if not label:
            label = evdev_name

        layer_name = "Normal" if self._current_layer == "base" else "Shift"
        self.v2_placeholder.set_visible(False)
        self.v2_editor_container.set_visible(True)

        while child := self.v2_forms_box.get_first_child():
            self.v2_forms_box.remove(child)

        is_editable = self.v2_session.is_editable_key(evdev_name)
        if not is_editable:
            self.v2_key_title.set_text(f"Key: {label} ({evdev_name}) — Fixed Vowel Key")
            self.v2_key_subtitle.set_text(
                "This key is fixed for vowel typing and cannot be edited in this version."
            )
            self.v2_forms_box.set_visible(False)
            self.v2_direct_lbl.set_visible(False)
            self.v2_actions_box.set_visible(False)
            return

        self.v2_actions_box.set_visible(True)
        self.v2_key_title.set_text(f"Key: {label} ({evdev_name}) — {layer_name} Layer")

        entry = self.v2_session.get_entry(self._current_layer, evdev_name)

        if isinstance(entry, list) and len(entry) >= 7:
            self.v2_key_subtitle.set_text(f"Ethiopic Syllable Family: {entry[0]}")
            self.v2_direct_lbl.set_visible(False)
            self.v2_forms_box.set_visible(True)

            for idx, ch in enumerate(entry[:7], start=1):
                btn = Gtk.Button()
                btn.set_size_request(42, 42)
                btn_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                btn_box.set_valign(Gtk.Align.CENTER)
                lbl_i = Gtk.Label(label=str(idx))
                lbl_i.add_css_class("dim-label")
                lbl_c = Gtk.Label(label=ch)
                lbl_c.add_css_class("title-3")
                btn_box.append(lbl_i)
                btn_box.append(lbl_c)
                btn.set_child(btn_box)
                btn.connect(
                    "clicked",
                    lambda _, form_idx=idx: self._on_v2_open_single_letter_picker(
                        evdev_name, form_idx, entry
                    ),
                )
                self.v2_forms_box.append(btn)

            self.btn_replace_family.set_visible(True)
            self.btn_change_direct.set_visible(False)
            self.btn_clear_key.set_visible(True)
            self.btn_reset_key.set_visible(True)

        elif isinstance(entry, str):
            self.v2_key_subtitle.set_text("Direct Character Mapping")
            self.v2_direct_lbl.set_text(f"Direct Character: {entry}")
            self.v2_direct_lbl.set_visible(True)
            self.v2_forms_box.set_visible(False)

            self.btn_replace_family.set_visible(True)
            self.btn_change_direct.set_visible(True)
            self.btn_clear_key.set_visible(True)
            self.btn_reset_key.set_visible(True)

        else:
            self.v2_key_subtitle.set_text("(Unassigned key on this layer)")
            self.v2_direct_lbl.set_visible(False)
            self.v2_forms_box.set_visible(False)

            self.btn_replace_family.set_visible(True)
            self.btn_change_direct.set_visible(True)
            self.btn_clear_key.set_visible(False)
            self.btn_reset_key.set_visible(True)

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
            self._v2_refresh_all()
            self._show_banner(
                "Layout saved successfully. Changes apply when you click into a text field.",
                is_error=False,
            )
        else:
            err_str = "; ".join(res.errors)
            self._show_banner(f"Failed to save layout: {err_str}", is_error=True)

    def _v2_refresh_keyboard_view(self) -> None:
        for evdev_name, (_, _, lbl_amharic) in self._key_button_map.items():
            entry = self.v2_session.get_entry(self._current_layer, evdev_name)
            char_val = ""
            if isinstance(entry, list) and entry:
                char_val = entry[0]
            elif isinstance(entry, str):
                char_val = entry

            if char_val:
                lbl_amharic.set_markup(f"<span size='medium' weight='bold'>{char_val}</span>")
            else:
                lbl_amharic.set_text(" ")

    def _v2_refresh_all(self) -> None:
        self._v2_refresh_keyboard_view()
        if self._v2_selected_key:
            self._v2_populate_edit_panel(self._v2_selected_key)
            self._v2_highlight_selected_key(self._v2_selected_key)
        else:
            self._v2_highlight_selected_key(None)
        self._v2_update_button_states()
        self._v2_update_duplicates()

    def _v2_update_button_states(self) -> None:
        is_dirty = self.v2_session.is_dirty
        self.btn_save.set_sensitive(is_dirty)
        self.btn_discard.set_sensitive(is_dirty)

    def _v2_update_duplicates(self) -> None:
        dups = self.v2_session.duplicate_report()
        if dups:
            self.dup_warning_banner.set_text("Warning: " + "\n".join(dups))
            self.dup_warning_banner.set_visible(True)
        else:
            self.dup_warning_banner.set_visible(False)

    # =========================================================================
    # V1 UI Implementation (Unchanged backward compatibility)
    # =========================================================================

    def _build_v1_ui(self) -> None:
        layout_data = self.session.get_current()
        layout_name = layout_data.get("name", self.layout_key)

        header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)

        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title_box.set_hexpand(True)

        title_label = Gtk.Label(label="Key Assignments", halign=Gtk.Align.START)
        title_label.add_css_class("title-2")
        title_box.append(title_label)

        sub_label = Gtk.Label(
            label=f"Editing: {layout_name} ({self.layout_key})",
            halign=Gtk.Align.START,
        )
        sub_label.add_css_class("dim-label")
        title_box.append(sub_label)

        header_box.append(title_box)

        self.btn_discard = Gtk.Button(label="Discard Changes")
        self.btn_discard.set_sensitive(False)
        self.btn_discard.connect("clicked", lambda _: self.discard_changes())
        header_box.append(self.btn_discard)

        self.btn_save = Gtk.Button(label="Save")
        self.btn_save.add_css_class("suggested-action")
        self.btn_save.set_sensitive(False)
        self.btn_save.connect("clicked", lambda _: self._on_save_clicked())
        header_box.append(self.btn_save)

        self.append(header_box)

        self.status_banner = Gtk.Label(visible=False, halign=Gtk.Align.START)
        self.append(self.status_banner)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_hexpand(True)
        scrolled.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)

        self.kb_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.kb_box.set_halign(Gtk.Align.CENTER)
        self.kb_box.set_valign(Gtk.Align.CENTER)
        self.kb_box.set_margin_top(8)
        self.kb_box.set_margin_bottom(8)

        self._render_keyboard_keys()
        scrolled.set_child(self.kb_box)
        self.append(scrolled)

        self.edit_panel = self._build_edit_panel()
        self.append(self.edit_panel)

    def _build_edit_panel(self) -> Gtk.Widget:
        panel_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        panel_box.set_margin_top(8)

        self.placeholder_label = Gtk.Label(
            label="Click any key on the keyboard above to assign or edit its Amharic characters.",
            halign=Gtk.Align.CENTER,
            visible=True,
        )
        self.placeholder_label.add_css_class("dim-label")
        panel_box.append(self.placeholder_label)

        self.editor_container = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=8, visible=False
        )

        self.edit_key_title = Gtk.Label(label="Selected Key", halign=Gtk.Align.START)
        self.edit_key_title.add_css_class("title-3")
        self.editor_container.append(self.edit_key_title)

        fields_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=24)

        base_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        base_box.append(Gtk.Label(label="Base Character:"))
        self.entry_base = Gtk.Entry()
        self.entry_base.set_max_length(1)
        self.entry_base.set_width_chars(6)
        base_box.append(self.entry_base)

        btn_clear_base = Gtk.Button(label="Clear")
        btn_clear_base.connect("clicked", lambda _: self.entry_base.set_text(""))
        base_box.append(btn_clear_base)
        fields_box.append(base_box)

        shift_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        shift_box.append(Gtk.Label(label="Shift Character:"))
        self.entry_shift = Gtk.Entry()
        self.entry_shift.set_max_length(1)
        self.entry_shift.set_width_chars(6)
        shift_box.append(self.entry_shift)

        btn_clear_shift = Gtk.Button(label="Clear")
        btn_clear_shift.connect("clicked", lambda _: self.entry_shift.set_text(""))
        shift_box.append(btn_clear_shift)
        fields_box.append(shift_box)

        actions_box = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, spacing=8, halign=Gtk.Align.END
        )
        actions_box.set_hexpand(True)

        btn_cancel_key = Gtk.Button(label="Cancel")
        btn_cancel_key.connect("clicked", lambda _: self._on_cancel_key_edit())
        actions_box.append(btn_cancel_key)

        btn_apply_key = Gtk.Button(label="Apply")
        btn_apply_key.add_css_class("accent")
        btn_apply_key.connect("clicked", lambda _: self._on_apply_key_edit())
        actions_box.append(btn_apply_key)

        fields_box.append(actions_box)
        self.editor_container.append(fields_box)

        self.edit_error_label = Gtk.Label(visible=False, halign=Gtk.Align.START)
        self.edit_error_label.add_css_class("error")
        self.editor_container.append(self.edit_error_label)

        panel_box.append(self.editor_container)
        return panel_box

    def _render_keyboard_keys(self) -> None:
        while child := self.kb_box.get_first_child():
            self.kb_box.remove(child)

        self._key_button_map.clear()
        rows = build_keyboard_rows(self.session.get_current())

        for row in rows:
            row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            row_box.set_halign(Gtk.Align.CENTER)

            for key in row:
                btn, lbl_latin, lbl_amharic = self._create_key_widget(key)
                if key["evdev_name"]:
                    self._key_button_map[key["evdev_name"]] = (
                        btn,
                        lbl_latin,
                        lbl_amharic,
                    )
                row_box.append(btn)

            self.kb_box.append(row_box)

    def _create_key_widget(
        self, key: dict[str, Any]
    ) -> tuple[Gtk.Button, Gtk.Label, Gtk.Label]:
        evdev_name = key["evdev_name"]
        label = key["label"]
        base_char = key["base_char"]

        btn = Gtk.Button()
        btn.set_can_focus(False)

        if evdev_name and evdev_name in ALLOWED_KEYS:
            btn.set_sensitive(True)
            btn.connect("clicked", lambda _, k=key: self._on_key_clicked(k))
        else:
            btn.set_sensitive(False)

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

        lbl_latin = Gtk.Label()
        lbl_latin.set_markup(f"<span size='x-small' alpha='65%'>{label}</span>")
        content.append(lbl_latin)

        lbl_amharic = Gtk.Label()
        if base_char:
            lbl_amharic.set_markup(
                f"<span size='large' weight='bold'>{base_char}</span>"
            )
        else:
            lbl_amharic.set_text(" ")
        content.append(lbl_amharic)

        btn.set_child(content)
        return btn, lbl_latin, lbl_amharic

    def _on_key_clicked(self, key_data: dict[str, Any]) -> None:
        self._selected_key_data = key_data
        evdev_name = key_data["evdev_name"]
        if not evdev_name:
            return
        self._populate_edit_panel(evdev_name)

    def _populate_edit_panel(self, evdev_name: str) -> None:
        curr = self.session.get_current()
        layers = curr.get("layers", {})
        base_val = layers.get("base", {}).get(evdev_name, "")
        shift_val = layers.get("shift", {}).get(evdev_name, "")

        label = (
            self._selected_key_data["label"]
            if self._selected_key_data
            else evdev_name
        )
        self.edit_key_title.set_text(f"Key: {label} ({evdev_name})")
        self.entry_base.set_text(base_val or "")
        self.entry_shift.set_text(shift_val or "")

        self.edit_error_label.set_visible(False)
        self.placeholder_label.set_visible(False)
        self.editor_container.set_visible(True)

    def _on_apply_key_edit(self) -> None:
        if not self._selected_key_data:
            return

        evdev_name = self._selected_key_data["evdev_name"]
        if not evdev_name:
            return

        new_base = self.entry_base.get_text().strip() or None
        new_shift = self.entry_shift.get_text().strip() or None

        err_base = self.session.set_assignment(evdev_name, "base", new_base)
        if err_base:
            self.edit_error_label.set_text(f"Base layer error: {err_base[0]}")
            self.edit_error_label.set_visible(True)
            return

        err_shift = self.session.set_assignment(evdev_name, "shift", new_shift)
        if err_shift:
            self.edit_error_label.set_text(f"Shift layer error: {err_shift[0]}")
            self.edit_error_label.set_visible(True)
            return

        self.edit_error_label.set_visible(False)

        if evdev_name in self._key_button_map:
            _, _, lbl_amharic = self._key_button_map[evdev_name]
            if new_base:
                lbl_amharic.set_markup(
                    f"<span size='large' weight='bold'>{new_base}</span>"
                )
            else:
                lbl_amharic.set_text(" ")

        self._update_button_states()
        self._show_banner(f"Applied changes to {evdev_name} (in-memory).", is_error=False)

    def _on_cancel_key_edit(self) -> None:
        if self._selected_key_data and self._selected_key_data["evdev_name"]:
            self._populate_edit_panel(self._selected_key_data["evdev_name"])
        else:
            self.editor_container.set_visible(False)
            self.placeholder_label.set_visible(True)

    def _on_save_clicked(self) -> None:
        curr_layout = self.session.get_current()
        res = self.config_manager.save_layout(self.layout_key, curr_layout)
        if res.ok:
            self.session = LayoutEditSession(curr_layout)
            self._update_button_states()
            self._show_banner("Layout saved successfully.", is_error=False)
        else:
            err_str = "; ".join(res.errors)
            self._show_banner(f"Failed to save layout: {err_str}", is_error=True)

    def _refresh_keyboard_view(self) -> None:
        curr = self.session.get_current()
        base_layer = curr.get("layers", {}).get("base", {})
        for evdev_name, (_, _, lbl_amharic) in self._key_button_map.items():
            base_char = base_layer.get(evdev_name)
            if isinstance(base_char, list) and base_char and isinstance(base_char[0], str):
                base_char = base_char[0]
            if base_char and isinstance(base_char, str):
                lbl_amharic.set_markup(
                    f"<span size='large' weight='bold'>{base_char}</span>"
                )
            else:
                lbl_amharic.set_text(" ")

    def _update_button_states(self) -> None:
        has_changes = self.session.has_unsaved_changes()
        self.btn_save.set_sensitive(has_changes)
        self.btn_discard.set_sensitive(has_changes)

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
        """Show confirmation dialog when attempting to navigate away with unsaved edits."""
        if HAS_ADW and hasattr(Adw, "AlertDialog"):
            dialog = Adw.AlertDialog(
                heading="Unsaved Changes",
                body="You have unsaved changes in Key Assignments. Do you want to stay or discard your changes?",
            )
            dialog.add_response("stay", "Stay")
            dialog.add_response("discard", "Discard")
            dialog.set_response_appearance("discard", Adw.ResponseAppearance.DESTRUCTIVE)
            dialog.set_default_response("stay")
            dialog.set_close_response("stay")

            def on_response(_dialog: Adw.AlertDialog, response: str) -> None:
                if response == "discard":
                    self.discard_changes()
                    on_discard()

            dialog.connect("response", on_response)
            dialog.present(parent_window)
        elif hasattr(Gtk, "AlertDialog"):
            alert = Gtk.AlertDialog(
                message="Unsaved Changes",
                detail="You have unsaved changes in Key Assignments. Do you want to stay or discard your changes?",
                buttons=["Stay", "Discard"],
                cancel_button=0,
                default_button=0,
            )

            def on_alert_finish(_alert: Gtk.AlertDialog, result: Any) -> None:
                try:
                    idx = alert.choose_finish(result)
                    if idx == 1:
                        self.discard_changes()
                        on_discard()
                except Exception:
                    pass

            alert.choose(parent_window, None, on_alert_finish)
        else:
            self.discard_changes()
            on_discard()
