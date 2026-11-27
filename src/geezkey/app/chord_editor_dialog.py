"""Editor dialog for customizable letter shortcuts (step L2c).

Allows creating, editing, replacing, and removing letter shortcut chords
(Ctrl+Shift+<key> / Ctrl+Shift+Alt+<key>).
Saves immediately to the layout JSON file.
"""

from __future__ import annotations

from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
try:
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    HAS_ADW = True
except (ValueError, ImportError):
    HAS_ADW = False

from gi.repository import Gdk, Gtk

from geezkey.app.letter_picker_dialog import LetterPickerDialog
from geezkey.core.chords import (
    check_language_switch_conflict,
    find_conflict,
    get_known_keys,
    remove_chord,
    set_chord,
    validate_chord,
    validate_value,
)
from geezkey.core.config_manager import ConfigManager
from geezkey.core.labialized import format_chord_display
from geezkey.core.v2_editor import KEY_LABEL_MAP


class ChordEditorDialog(Gtk.Window):
    """Dialog for adding or editing a letter shortcut chord."""

    def __init__(
        self,
        parent_window: Gtk.Window | None,
        config_manager: ConfigManager,
        layout_name: str,
        chord: str | None = None,
        on_saved: Callable[[], None] | None = None,
        on_toast: Callable[[str], None] | None = None,
        **kwargs: Any,
    ) -> None:
        title = "Edit Letter Shortcut" if chord else "Add Letter Shortcut"
        super().__init__(
            title=title,
            modal=True,
            transient_for=parent_window,
            **kwargs,
        )
        self.set_default_size(360, 520)
        self.set_size_request(320, 380)

        self.config_manager = config_manager
        self.layout_name = layout_name
        self.editing_chord = chord
        self.on_saved = on_saved
        self.on_toast = on_toast

        # Load layout
        self.layout, _ = self.config_manager.load_layout(self.layout_name)
        if not isinstance(self.layout, dict):
            self.layout = {"schema_version": 2, "layers": {"base": {}, "shift": {}}}

        self.known_keys = get_known_keys(self.layout)
        if not self.known_keys:
            self.known_keys = ["KEY_A"]

        # Escape key controller
        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.connect("key-pressed", self._on_key_pressed)
        self.add_controller(key_ctrl)

        self._build_ui()
        self._init_values()

    def _on_key_pressed(
        self, _ctrl: Gtk.EventControllerKey, keyval: int, _keycode: int, _state: int
    ) -> bool:
        if keyval == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def _build_ui(self) -> None:
        # Header bar
        if HAS_ADW and hasattr(Adw, "HeaderBar"):
            header = Adw.HeaderBar()
            header.set_show_start_title_buttons(True)
            header.set_show_end_title_buttons(True)
        else:
            header = Gtk.HeaderBar()
        self.set_titlebar(header)

        # Scrolled container so dialog never overflows at 360x640
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroller.set_vexpand(True)
        scroller.set_hexpand(True)

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        content.set_margin_top(16)
        content.set_margin_bottom(16)
        content.set_margin_start(16)
        content.set_margin_end(16)

        # Section 1: Combination
        sec_combo_lbl = Gtk.Label(label="Shortcut Combination", halign=Gtk.Align.START)
        sec_combo_lbl.add_css_class("heading")
        content.append(sec_combo_lbl)

        # Radio buttons for modifier prefix
        mod_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.radio_ctrl_shift = Gtk.CheckButton(label="Ctrl+Shift")
        self.radio_ctrl_shift.set_active(True)
        self.radio_ctrl_shift_alt = Gtk.CheckButton(label="Ctrl+Shift+Alt")
        self.radio_ctrl_shift_alt.set_group(self.radio_ctrl_shift)
        self.radio_ctrl_shift.connect("toggled", lambda _: self._update_preview())
        self.radio_ctrl_shift_alt.connect("toggled", lambda _: self._update_preview())
        mod_box.append(self.radio_ctrl_shift)
        mod_box.append(self.radio_ctrl_shift_alt)
        content.append(mod_box)

        # Key selector dropdown
        key_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        lbl_key = Gtk.Label(label="Key:", halign=Gtk.Align.START)
        key_row.append(lbl_key)

        display_keys = [
            KEY_LABEL_MAP.get(k, k[4:] if k.startswith("KEY_") else k)
            for k in self.known_keys
        ]
        self.dropdown_key = Gtk.DropDown.new_from_strings(display_keys)
        self.dropdown_key.set_hexpand(True)
        self.dropdown_key.connect("notify::selected", lambda *_: self._update_preview())
        key_row.append(self.dropdown_key)
        content.append(key_row)

        # Combination live preview card
        preview_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        preview_box.add_css_class("card")
        preview_box.set_margin_top(4)
        preview_box.set_margin_bottom(4)
        lbl_preview_title = Gtk.Label(label="Shortcut:", halign=Gtk.Align.START)
        lbl_preview_title.set_margin_start(10)
        lbl_preview_title.set_margin_top(6)
        lbl_preview_title.set_margin_bottom(6)
        lbl_preview_title.add_css_class("dim-label")

        self.lbl_combo_preview = Gtk.Label(label="Ctrl+Shift+A", halign=Gtk.Align.START)
        self.lbl_combo_preview.add_css_class("heading")
        self.lbl_combo_preview.set_margin_top(6)
        self.lbl_combo_preview.set_margin_bottom(6)
        self.lbl_combo_preview.set_margin_end(10)

        preview_box.append(lbl_preview_title)
        preview_box.append(self.lbl_combo_preview)
        content.append(preview_box)

        # Section 2: Character
        sec_char_lbl = Gtk.Label(label="Output Character", halign=Gtk.Align.START)
        sec_char_lbl.add_css_class("heading")
        sec_char_lbl.set_margin_top(8)
        content.append(sec_char_lbl)

        char_entry_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.entry_char = Gtk.Entry()
        self.entry_char.set_placeholder_text("1 to 4 characters...")
        self.entry_char.set_hexpand(True)
        self.entry_char.connect("changed", lambda _: self._on_char_changed())
        char_entry_box.append(self.entry_char)

        self.btn_picker = Gtk.Button(label="Choose letter...")
        self.btn_picker.connect("clicked", self._on_choose_letter_clicked)
        char_entry_box.append(self.btn_picker)
        content.append(char_entry_box)

        # Character live preview box
        char_prev_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        char_prev_box.add_css_class("card")
        char_prev_box.set_margin_top(4)
        char_prev_box.set_margin_bottom(4)
        lbl_cp_title = Gtk.Label(label="Preview:", halign=Gtk.Align.START)
        lbl_cp_title.set_margin_start(10)
        lbl_cp_title.set_margin_top(6)
        lbl_cp_title.set_margin_bottom(6)
        lbl_cp_title.add_css_class("dim-label")

        self.lbl_char_preview = Gtk.Label(label="", halign=Gtk.Align.START)
        self.lbl_char_preview.add_css_class("ethiopic")
        self.lbl_char_preview.add_css_class("title-2")
        self.lbl_char_preview.set_margin_top(6)
        self.lbl_char_preview.set_margin_bottom(6)
        self.lbl_char_preview.set_margin_end(10)

        char_prev_box.append(lbl_cp_title)
        char_prev_box.append(self.lbl_char_preview)
        content.append(char_prev_box)

        # Inline error banner
        self.error_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.lbl_error = Gtk.Label(label="", halign=Gtk.Align.START)
        self.lbl_error.add_css_class("error")
        self.lbl_error.set_wrap(True)
        self.error_box.append(self.lbl_error)
        self.error_box.set_visible(False)
        content.append(self.error_box)

        # Inline replacement prompt box
        self.prompt_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.prompt_box.add_css_class("card")
        self.prompt_box.set_margin_top(4)
        self.prompt_box.set_margin_bottom(4)

        self.lbl_prompt = Gtk.Label(label="", halign=Gtk.Align.START)
        self.lbl_prompt.set_wrap(True)
        self.lbl_prompt.set_margin_start(10)
        self.lbl_prompt.set_margin_end(10)
        self.lbl_prompt.set_margin_top(8)
        self.prompt_box.append(self.lbl_prompt)

        prompt_btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        prompt_btn_box.set_halign(Gtk.Align.END)
        prompt_btn_box.set_margin_end(10)
        prompt_btn_box.set_margin_bottom(8)

        self.btn_prompt_cancel = Gtk.Button(label="Cancel")
        self.btn_prompt_cancel.connect("clicked", lambda _: self._hide_prompt())
        prompt_btn_box.append(self.btn_prompt_cancel)

        self.btn_prompt_replace = Gtk.Button(label="Replace")
        self.btn_prompt_replace.add_css_class("suggested-action")
        self.btn_prompt_replace.connect("clicked", lambda _: self._confirm_replace())
        prompt_btn_box.append(self.btn_prompt_replace)

        self.prompt_box.append(prompt_btn_box)
        self.prompt_box.set_visible(False)
        content.append(self.prompt_box)

        # Action Buttons: Cancel, Remove (if editing), Save (indigo)
        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        btn_row.set_margin_top(12)

        self.btn_cancel = Gtk.Button(label="Cancel")
        self.btn_cancel.connect("clicked", lambda _: self.close())
        btn_row.append(self.btn_cancel)

        if self.editing_chord:
            self.btn_remove = Gtk.Button(label="Remove")
            self.btn_remove.add_css_class("destructive-action")
            self.btn_remove.connect("clicked", lambda _: self._on_remove_clicked())
            btn_row.append(self.btn_remove)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        btn_row.append(spacer)

        self.btn_save = Gtk.Button(label="Save")
        self.btn_save.add_css_class("suggested-action")
        self.btn_save.connect("clicked", lambda _: self._on_save_clicked())
        btn_row.append(self.btn_save)

        content.append(btn_row)

        scroller.set_child(content)
        self.set_child(scroller)

    def _init_values(self) -> None:
        if self.editing_chord:
            # Prefill existing chord
            is_alt = "alt" in self.editing_chord
            if is_alt:
                self.radio_ctrl_shift_alt.set_active(True)
            else:
                self.radio_ctrl_shift.set_active(True)

            key_name = self.editing_chord.split("+")[-1]
            if key_name in self.known_keys:
                idx = self.known_keys.index(key_name)
                self.dropdown_key.set_selected(idx)

            from geezkey.core.labialized import effective_chords
            chords = effective_chords(self.layout)
            existing_char = chords.get(self.editing_chord, "")
            self.entry_char.set_text(existing_char)

        self._update_preview()

    def _get_current_chord(self) -> str:
        idx = self.dropdown_key.get_selected()
        key_name = self.known_keys[idx] if 0 <= idx < len(self.known_keys) else "KEY_A"
        is_alt = self.radio_ctrl_shift_alt.get_active()
        prefix = "ctrl+shift+alt+" if is_alt else "ctrl+shift+"
        return f"{prefix}{key_name}"

    def _update_preview(self) -> None:
        chord = self._get_current_chord()
        self.lbl_combo_preview.set_text(format_chord_display(chord))
        self._hide_error()
        self._hide_prompt()
        is_conflict, conflict_msg = check_language_switch_conflict(chord)
        if is_conflict:
            self._show_error(conflict_msg)
            self.btn_save.set_sensitive(False)
        else:
            self.btn_save.set_sensitive(True)

    def _on_char_changed(self) -> None:
        val = self.entry_char.get_text()
        self.lbl_char_preview.set_text(val)
        self._hide_error()

    def _show_error(self, message: str) -> None:
        self.lbl_error.set_text(f"⚠️ {message}")
        self.error_box.set_visible(True)

    def _hide_error(self) -> None:
        self.error_box.set_visible(False)

    def _show_prompt(self, message: str) -> None:
        self.lbl_prompt.set_text(message)
        self.prompt_box.set_visible(True)

    def _hide_prompt(self) -> None:
        self.prompt_box.set_visible(False)

    def _on_choose_letter_clicked(self, _btn: Gtk.Button) -> None:
        picker = LetterPickerDialog(
            self,
            on_select=self._on_letter_selected,
        )
        picker.present()

    def _on_letter_selected(self, char: str) -> None:
        self.entry_char.set_text(char)
        self._on_char_changed()

    def _on_save_clicked(self) -> None:
        self._hide_error()
        self._hide_prompt()

        chord = self._get_current_chord()
        value = self.entry_char.get_text().strip()

        ok, err = validate_value(value)
        if not ok:
            self._show_error(err)
            return

        ok, err = validate_chord(chord, self.layout)
        if not ok:
            self._show_error(err)
            return

        conflict = find_conflict(self.layout, chord)
        if conflict is not None:
            # If editing existing shortcut and chord has not changed, proceed directly
            if self.editing_chord == chord:
                self._execute_save(chord, value, replace=True)
                return
            # Combination is already used: ask inline to replace
            self._show_prompt(f"Already assigned to '{conflict}'. Replace it?")
            return

        self._execute_save(chord, value, replace=False)

    def _confirm_replace(self) -> None:
        chord = self._get_current_chord()
        value = self.entry_char.get_text().strip()
        self._execute_save(chord, value, replace=True)

    def _execute_save(self, chord: str, value: str, replace: bool) -> None:
        ok, msg = set_chord(self.layout, chord, value, replace=replace)
        if not ok:
            self._show_error(msg)
            return

        save_res = self.config_manager.save_layout(self.layout_name, self.layout)
        if not save_res.ok:
            self._show_error(f"Failed to save layout: {'; '.join(save_res.errors)}")
            return

        self.close()

        if self.on_saved:
            self.on_saved()

        if self.on_toast:
            self.on_toast("Shortcut saved. Applies when you click into a text field.")

    def _on_remove_clicked(self) -> None:
        if not self.editing_chord:
            return

        ok, msg = remove_chord(self.layout, self.editing_chord)
        if not ok:
            self._show_error(msg)
            return

        save_res = self.config_manager.save_layout(self.layout_name, self.layout)
        if not save_res.ok:
            self._show_error(f"Failed to save layout: {'; '.join(save_res.errors)}")
            return

        self.close()

        if self.on_saved:
            self.on_saved()

        if self.on_toast:
            self.on_toast("Shortcut removed. Applies when you click into a text field.")
