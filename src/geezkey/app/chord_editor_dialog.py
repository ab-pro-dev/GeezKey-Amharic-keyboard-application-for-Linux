"""Editor dialog for customizable letter shortcuts (steps L2c/L2d).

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
from geezkey.core.chords import ChordEditorViewModel
from geezkey.core.config_manager import ConfigManager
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
        self._initializing = True

        # Load layout
        layout, _ = self.config_manager.load_layout(self.layout_name)
        if not isinstance(layout, dict):
            layout = {"schema_version": 2, "layers": {"base": {}, "shift": {}}}

        self.vm = ChordEditorViewModel(layout=layout, chord=chord)
        self.layout = self.vm.layout
        self.known_keys = self.vm.known_keys

        # Escape key controller
        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.connect("key-pressed", self._on_key_pressed)
        self.add_controller(key_ctrl)

        self._build_ui()
        self._init_values()
        self._initializing = False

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
        self.radio_ctrl_shift.connect("toggled", self._on_modifier_toggled)
        self.radio_ctrl_shift_alt.connect("toggled", self._on_modifier_toggled)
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
        self.dropdown_key.connect("notify::selected", self._on_key_selected)
        key_row.append(self.dropdown_key)
        content.append(key_row)

        # Combination display as key caps (non-editable look)
        self.caps_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.caps_box.set_halign(Gtk.Align.START)
        self.caps_box.set_margin_top(4)
        self.caps_box.set_margin_bottom(4)
        content.append(self.caps_box)

        # Section 2: Character
        sec_char_lbl = Gtk.Label(label="Output Character", halign=Gtk.Align.START)
        sec_char_lbl.add_css_class("heading")
        sec_char_lbl.set_margin_top(6)
        content.append(sec_char_lbl)

        char_entry_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.entry_char = Gtk.Entry()
        self.entry_char.set_placeholder_text("1 to 4 characters...")
        self.entry_char.set_hexpand(True)
        self.entry_char.connect("changed", self._on_char_changed)
        char_entry_box.append(self.entry_char)

        self.btn_picker = Gtk.Button(label="Choose letter...")
        self.btn_picker.connect("clicked", self._on_choose_letter_clicked)
        char_entry_box.append(self.btn_picker)
        content.append(char_entry_box)

        # Character live preview box: large (~2x), centered, ethiopic class
        char_prev_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        char_prev_box.add_css_class("card")
        char_prev_box.set_margin_top(4)
        char_prev_box.set_margin_bottom(4)

        lbl_cp_title = Gtk.Label(label="Preview", halign=Gtk.Align.CENTER)
        lbl_cp_title.set_margin_top(8)
        lbl_cp_title.add_css_class("dim-label")
        lbl_cp_title.add_css_class("caption")

        self.lbl_char_preview = Gtk.Label(label="", halign=Gtk.Align.CENTER)
        self.lbl_char_preview.set_hexpand(True)
        self.lbl_char_preview.add_css_class("ethiopic")
        self.lbl_char_preview.add_css_class("chord-char-preview")
        self.lbl_char_preview.set_margin_top(4)
        self.lbl_char_preview.set_margin_bottom(10)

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

        # Action Buttons: Remove on left (if editing), spacer, Cancel and Save on right
        btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        btn_row.set_margin_top(12)

        if self.vm.is_edit:
            self.btn_remove = Gtk.Button(label="Remove")
            self.btn_remove.add_css_class("destructive-soft")
            self.btn_remove.connect("clicked", lambda _: self._on_remove_clicked())
            btn_row.append(self.btn_remove)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        btn_row.append(spacer)

        self.btn_cancel = Gtk.Button(label="Cancel")
        self.btn_cancel.connect("clicked", lambda _: self.close())
        btn_row.append(self.btn_cancel)

        self.btn_save = Gtk.Button(label="Save")
        self.btn_save.add_css_class("suggested-action")
        self.btn_save.connect("clicked", lambda _: self._on_save_clicked())
        btn_row.append(self.btn_save)

        content.append(btn_row)

        scroller.set_child(content)
        self.set_child(scroller)

    def _init_values(self) -> None:
        if self.vm.use_alt:
            self.radio_ctrl_shift_alt.set_active(True)
        else:
            self.radio_ctrl_shift.set_active(True)

        if self.vm.key_name in self.known_keys:
            self.dropdown_key.set_selected(self.known_keys.index(self.vm.key_name))

        self.entry_char.set_text(self.vm.output_char)
        self.lbl_char_preview.set_text(self.vm.output_char)
        self._rebuild_key_caps()
        self._sync_validation_ui()

    def _rebuild_key_caps(self) -> None:
        while child := self.caps_box.get_first_child():
            self.caps_box.remove(child)

        caps = self.vm.key_caps
        for idx, cap_text in enumerate(caps):
            if idx > 0:
                plus = Gtk.Label(label="+")
                plus.add_css_class("dim-label")
                self.caps_box.append(plus)
            cap_lbl = Gtk.Label(label=cap_text)
            cap_lbl.add_css_class("key-cap")
            self.caps_box.append(cap_lbl)

    def _sync_validation_ui(self) -> None:
        self.btn_save.set_sensitive(self.vm.can_save)
        err = self.vm.visible_error
        if err:
            self._show_error(err)
        else:
            self._hide_error()

    def _on_modifier_toggled(self, _btn: Gtk.CheckButton) -> None:
        if self._initializing:
            return
        self.vm.set_use_alt(self.radio_ctrl_shift_alt.get_active())
        self._rebuild_key_caps()
        self._hide_prompt()
        self._sync_validation_ui()

    def _on_key_selected(self, *_args: Any) -> None:
        if self._initializing:
            return
        idx = self.dropdown_key.get_selected()
        if 0 <= idx < len(self.known_keys):
            self.vm.set_key_name(self.known_keys[idx])
        self._rebuild_key_caps()
        self._hide_prompt()
        self._sync_validation_ui()

    def _on_char_changed(self, _entry: Gtk.Entry) -> None:
        val = self.entry_char.get_text()
        self.lbl_char_preview.set_text(val)
        if self._initializing:
            return
        self.vm.set_output_char(val)
        self._sync_validation_ui()

    def _show_error(self, message: str) -> None:
        self.lbl_error.set_text(message)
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

    def _on_save_clicked(self) -> None:
        self._hide_prompt()
        status, msg = self.vm.attempt_save()
        if status == "error":
            self._sync_validation_ui()
            return
        if status == "confirm_replace":
            self._show_prompt(msg)
            return
        self._persist_and_close("Shortcut saved. Applies when you click into a text field.")

    def _confirm_replace(self) -> None:
        ok, msg = self.vm.confirm_replace()
        if not ok:
            self._show_error(msg)
            return
        self._persist_and_close("Shortcut saved. Applies when you click into a text field.")

    def _persist_and_close(self, toast_msg: str) -> None:
        save_res = self.config_manager.save_layout(self.layout_name, self.vm.layout)
        if not save_res.ok:
            self._show_error(f"Could not save layout: {'; '.join(save_res.errors)}")
            return

        self.close()

        if self.on_saved:
            self.on_saved()

        if self.on_toast:
            self.on_toast(toast_msg)

    def _on_remove_clicked(self) -> None:
        ok, msg = self.vm.remove()
        if not ok:
            self._show_error(msg)
            return
        self._persist_and_close("Shortcut removed. Applies when you click into a text field.")
