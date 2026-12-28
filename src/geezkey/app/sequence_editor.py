"""Small, draft-only editors shared by the assignment sections."""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gtk

from geezkey.core.typing_rules import EVENTS
from geezkey.core.vowels import key_to_short_label, key_to_typing_char


def spelling(keys):
    return "".join(key_to_typing_char(key) for key in keys)


def section_heading(title, action):
    header = Gtk.Box(spacing=8)
    header.append(Gtk.Label(label=title, xalign=0, hexpand=True, wrap=True,
                            css_classes=["title-2"]))
    action.set_valign(Gtk.Align.CENTER)
    header.append(action)
    return header


def mapping_list():
    rows = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, css_classes=["boxed-list"])
    rows.connect("row-activated", lambda _, row: row.edit())
    return rows


def mapping_row(glyph, title, detail, edit, *actions):
    row = Gtk.ListBoxRow(activatable=True)
    box = Gtk.Box(spacing=12, margin_top=10, margin_bottom=10,
                  margin_start=14, margin_end=14)
    box.append(Gtk.Label(label=glyph, width_chars=2, css_classes=["ethiopic", "title-2"]))
    labels = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, hexpand=True,
                     valign=Gtk.Align.CENTER)
    labels.append(Gtk.Label(label=title, xalign=0, wrap=True, css_classes=["heading"]))
    if detail and actions:
        labels.append(Gtk.Label(label=detail, xalign=0, wrap=True, css_classes=["dim-label", "caption"]))
    box.append(labels)
    if detail and not actions:
        box.append(Gtk.Label(label=detail, css_classes=["dim-label"]))
    button = Gtk.Button(icon_name="document-edit-symbolic", valign=Gtk.Align.CENTER,
                        tooltip_text=f"Edit {title}", css_classes=["flat"])
    button.connect("clicked", lambda _: edit())
    box.append(button)
    for action in actions:
        box.append(action)
    row.set_child(box)
    row.edit = edit
    return row


class SequenceEditor(Gtk.Window):
    def __init__(self, page, title, hint, initial, minimum):
        root = page.get_root()
        super().__init__(title=title, modal=True, default_width=380,
                         transient_for=root if isinstance(root, Gtk.Window) else None,
                         destroy_with_parent=True)
        self.page = page
        self.minimum = minimum
        self.swap = False
        self.box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                           margin_top=20, margin_bottom=20, margin_start=20, margin_end=20)
        self.set_child(self.box)
        self.box.append(Gtk.Label(label=hint, wrap=True, xalign=0))
        self.entry = Gtk.Entry(text=initial, activates_default=True)
        self.entry.get_delegate().set_property("im-module", "gtk-im-context-simple")
        self.box.append(self.entry)
        self.preview = Gtk.Label(wrap=True, css_classes=["title-2", "ethiopic"])
        self.error = Gtk.Label(xalign=0, wrap=True, max_width_chars=36, css_classes=["error"])
        self.apply_button = Gtk.Button(label="Apply", css_classes=["suggested-action"])
        self.apply_button.connect("clicked", self._apply)
        self.set_default_widget(self.apply_button)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._escape)
        self.add_controller(keys)

    def _escape(self, controller, key, code, state):
        if key == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def _finish(self):
        self.box.append(self.preview)
        self.box.append(self.error)
        actions = Gtk.Box(spacing=8)
        if self.minimum == 1:
            clear = Gtk.Button(label="Clear", css_classes=["flat"])
            clear.connect("clicked", lambda _: self.entry.set_text(""))
            actions.append(clear)
        actions.append(Gtk.Box(hexpand=True))
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda _: self.close())
        actions.append(cancel)
        actions.append(self.apply_button)
        self.box.append(actions)
        self.entry.connect("changed", self._refresh)
        self._refresh()
        self.entry.grab_focus()
        return self

    @classmethod
    def vowel(cls, page, mode, form, initial, prefix, glyph):
        dialog = cls(page, f"Edit form {form}", "Type one to three keys, or clear the field to unassign.",
                     initial, 1)
        session = page.v2_session

        def submit(keys, swap):
            if mode == "consonants":
                return session.set_vowel_sequence(form, keys or None, allow_swap=swap)
            return session.set_standalone_sequence(mode, form, keys or None, allow_swap=swap)

        dialog.submit = submit
        dialog.example = lambda text: f"{prefix}{text}   →   {glyph}" if text else "Unassigned"
        return dialog._finish()

    @classmethod
    def consonant(cls, page, index=None):
        session = page.v2_session
        old = session.get_consonant_sequences()[index] if index is not None else None
        dialog = cls(page, "Edit sequence" if old else "Add sequence",
                     "Type two or three consonant keys.", spelling(old["keys"]) if old else "", 2)
        targets = [(layer, key, glyph) for layer in ("base", "shift")
                   for key, glyph in session.get_family_keys_for_layer(layer)]
        labels = [f"{glyph}    ·    " + ("Shift + " if layer == "shift" else "") + key_to_short_label(key)
                  for layer, key, glyph in targets]
        picker = Gtk.DropDown.new_from_strings(labels)
        if old:
            for i, (layer, key, _) in enumerate(targets):
                if old["target"] == {"key": key, "layer": layer}:
                    picker.set_selected(i)
                    break
        dialog.box.append(Gtk.Label(label="Letter family", xalign=0))
        dialog.box.append(picker)
        picker.connect("notify::selected", dialog._refresh)

        def submit(keys, swap):
            layer, key, _ = targets[picker.get_selected()]
            if index is None:
                result = session.add_consonant_sequence(keys, key, layer)
            else:
                result = session.update_consonant_sequence(index, keys, key, layer)
            return (*result, None)

        def example(text):
            if not targets:
                return ""
            layer, key, glyph = targets[picker.get_selected()]
            family = session.get_entry(layer, key)
            ending = spelling(session.get_vowel_sequences().get(1, []))
            return f"{text}{ending}   →   {glyph}" if ending else f"{text}   →   {family[5]}"

        dialog.submit = submit
        dialog.example = example
        dialog.no_targets = not targets
        return dialog._finish()

    def _feedback(self, message):
        self.error.set_text(message)
        self.error.set_visible(bool(message))

    def _refresh(self, *_):
        self.swap = False
        self.apply_button.set_label("Apply")
        text = self.entry.get_text().lower()
        message = ""
        if getattr(self, "no_targets", False):
            message = "Assign a letter family in Keys first."
        elif any(c not in EVENTS or EVENTS[c][1] for c in text):
            message = "Use unshifted English keys without spaces."
        elif len(text) > 3 or (self.minimum == 2 and len(text) < 2):
            message = f"Use {self.minimum} to 3 keys."
        valid = not message
        self._feedback(message if text or getattr(self, "no_targets", False) else "")
        self.apply_button.set_sensitive(valid)
        self.preview.set_visible(valid)
        if valid:
            self.preview.set_text(self.example(text))

    def _apply(self, _):
        keys = [EVENTS[c][0] for c in self.entry.get_text().lower()]
        ok, message, conflict = self.submit(keys, self.swap)
        if ok:
            self.page._v2_refresh_all()
            self.close()
        elif conflict:
            self.swap = True
            self._feedback(f"Form {conflict} already uses these keys. Swap the two forms?")
            self.apply_button.set_label("Swap")
        else:
            self._feedback(message)
