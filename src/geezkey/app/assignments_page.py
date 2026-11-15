"""Key assignments page and layout edit session for GeezKey."""

from __future__ import annotations

import copy
import json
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

from gi.repository import Gtk

from geezkey.app.layout_page import build_keyboard_rows
from geezkey.core.config_manager import ConfigManager
from geezkey.core.validation import ALLOWED_KEYS, ALLOWED_LAYERS, validate_layout


class LayoutEditSession:
    """In-memory layout editing session with stage-then-save semantics."""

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
            return ["Editing vowel-mode layout (schema_version 2) is not supported in this version."]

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
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=16, **kwargs)
        self.set_margin_top(16)
        self.set_margin_bottom(16)
        self.set_margin_start(16)
        self.set_margin_end(16)

        self.config_manager = config_manager
        self.config_manager.ensure_initialized()
        self.layout_key = layout_key or get_active_layout_key(config_manager)

        layout_data, _ = self.config_manager.load_layout(self.layout_key)
        self.session = LayoutEditSession(layout_data)

        self._selected_key_data: dict[str, Any] | None = None
        self._key_button_map: dict[str, tuple[Gtk.Button, Gtk.Label, Gtk.Label]] = {}

        self._build_ui()

    def reload_layout(self, layout_key: str | None = None) -> None:
        """Reload the key assignment session for the active layout."""
        if layout_key is None:
            layout_key = get_active_layout_key(self.config_manager)
        self.layout_key = layout_key
        layout_data, _ = self.config_manager.load_layout(self.layout_key)
        self.session = LayoutEditSession(layout_data)
        self._selected_key_data = None
        self._key_button_map.clear()
        child = self.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            self.remove(child)
            child = next_child
        self._build_ui()

    def has_unsaved_changes(self) -> bool:
        """Check whether the edit session has unsaved modifications."""
        return self.session.has_unsaved_changes()

    def discard_changes(self) -> None:
        """Discard in-memory changes and refresh view."""
        self.session.discard_changes()
        self._refresh_keyboard_view()
        self._update_button_states()
        if self._selected_key_data:
            self._populate_edit_panel(self._selected_key_data["evdev_name"])
        self._show_banner("Changes discarded.", is_error=False)

    def _build_ui(self) -> None:
        layout_data = self.session.get_current()
        layout_name = layout_data.get("name", self.layout_key)

        # 1. Top action header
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

        # Discard button
        self.btn_discard = Gtk.Button(label="Discard Changes")
        self.btn_discard.set_sensitive(False)
        self.btn_discard.connect("clicked", lambda _: self.discard_changes())
        header_box.append(self.btn_discard)

        # Save button
        self.btn_save = Gtk.Button(label="Save")
        self.btn_save.add_css_class("suggested-action")
        self.btn_save.set_sensitive(False)
        self.btn_save.connect("clicked", lambda _: self._on_save_clicked())
        header_box.append(self.btn_save)

        self.append(header_box)

        # 2. Vowel mode guard banner
        is_v2 = (layout_data.get("schema_version") == 2)
        if is_v2:
            if HAS_ADW and hasattr(Adw, "Banner"):
                v2_banner = Adw.Banner(
                    title="This layout uses vowel mode. The editor for it arrives in a later version."
                )
                v2_banner.set_revealed(True)
                self.append(v2_banner)
            else:
                v2_banner = Gtk.Label(
                    label="This layout uses vowel mode. The editor for it arrives in a later version."
                )
                v2_banner.add_css_class("accent")
                self.append(v2_banner)

        # 3. Status / Error banner
        self.status_banner = Gtk.Label(visible=False, halign=Gtk.Align.START)
        self.append(self.status_banner)

        # 4. Scrolled Keyboard area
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

        # 5. Inline Edit Area
        self.edit_panel = self._build_edit_panel()
        self.append(self.edit_panel)

    def _build_edit_panel(self) -> Gtk.Widget:
        panel_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        panel_box.set_margin_top(8)

        # Placeholder label when no key is selected
        msg = (
            "This layout uses vowel mode. The editor for it arrives in a later version."
            if self.session.get_current().get("schema_version") == 2
            else "Click any key on the keyboard above to assign or edit its Amharic characters."
        )
        self.placeholder_label = Gtk.Label(
            label=msg,
            halign=Gtk.Align.CENTER,
        )
        self.placeholder_label.add_css_class("dim-label")
        panel_box.append(self.placeholder_label)

        # Editor container (hidden until a key is clicked)
        self.editor_container = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=8, visible=False
        )

        # Key selection heading
        self.edit_key_title = Gtk.Label(
            label="Selected Key", halign=Gtk.Align.START
        )
        self.edit_key_title.add_css_class("title-3")
        self.editor_container.append(self.edit_key_title)

        # Input fields grid
        fields_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=24)

        # Base layer field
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

        # Shift layer field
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

        # Buttons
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

        # Inline error label
        self.edit_error_label = Gtk.Label(
            visible=False, halign=Gtk.Align.START
        )
        self.edit_error_label.add_css_class("error")
        self.editor_container.append(self.edit_error_label)

        panel_box.append(self.editor_container)
        return panel_box

    def _render_keyboard_keys(self) -> None:
        # Clear existing rows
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

        # Only keys in ALLOWED_KEYS are clickable, unless layout is v2 (read-only)
        is_v2 = (self.session.get_current().get("schema_version") == 2)
        if not is_v2 and evdev_name and evdev_name in ALLOWED_KEYS:
            btn.set_sensitive(True)
            btn.connect("clicked", lambda _, k=key: self._on_key_clicked(k))
        else:
            btn.set_sensitive(False)

        # Sizing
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
        if self.session.get_current().get("schema_version") == 2:
            return
        self._selected_key_data = key_data
        evdev_name = key_data["evdev_name"]
        if not evdev_name:
            return

        self._populate_edit_panel(evdev_name)

    def _populate_edit_panel(self, evdev_name: str) -> None:
        if self.session.get_current().get("schema_version") == 2:
            return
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

        # Update button visual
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
        if self.session.get_current().get("schema_version") == 2:
            return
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
        if self.session.get_current().get("schema_version") == 2:
            self.btn_save.set_sensitive(False)
            self.btn_discard.set_sensitive(False)
            return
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
                    if idx == 1:  # Discard
                        self.discard_changes()
                        on_discard()
                except Exception:
                    pass

            alert.choose(parent_window, None, on_alert_finish)
        else:
            # Fallback if dialog APIs are unavailable
            self.discard_changes()
            on_discard()
