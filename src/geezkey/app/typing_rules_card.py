"""Per-layout typing rules in Key Assignments."""

from collections.abc import Callable

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk, Pango

from geezkey.app.letter_picker_dialog import SingleLetterPickerDialog
from geezkey.app.sequence_editor import mapping_list, mapping_row, section_heading
from geezkey.core.compose_engine import ComposeEngine
from geezkey.core.typing_rules import EVENTS, overlaps, sequence_error
from geezkey.core.v2_editor import V2LayoutEditSession


class TypingRulesCard(Gtk.Box):
    def __init__(self, session: V2LayoutEditSession, changed: Callable[[], None]):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.session = session
        self.changed = changed
        self.set_spacing(14)
        add = Gtk.Button(label="Add rule", css_classes=["suggested-action"])
        add.connect("clicked", lambda *_: self.open_editor())
        self.append(section_heading("Typing rules", add))
        self.append(Gtk.Label(
            label="Choose another way to type a single character. Uppercase and lowercase keys count separately.",
            xalign=0, wrap=True, css_classes=["dim-label"],
        ))
        self.empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12,
                             css_classes=["editor-card"])
        self.empty.append(Gtk.Label(label="bwa   →   ቧ", margin_top=24, css_classes=["title-1", "ethiopic"]))
        self.empty.append(Gtk.Label(label="Try adding bwa as another way to type ቧ.",
                                    wrap=True, justify=Gtk.Justification.CENTER))
        example = Gtk.Button(label="Try this example", halign=Gtk.Align.CENTER, margin_bottom=24)
        example.connect("clicked", lambda _: self.open_editor(output="ቧ", example="bwa"))
        self.empty.append(example)
        self.append(self.empty)
        self.rows = mapping_list()
        self.append(self.rows)
        self.refresh()

    def refresh(self) -> None:
        while child := self.rows.get_first_child():
            self.rows.remove(child)
        rules = self.session.get_typing_rules()
        self.empty.set_visible(not rules)
        self.rows.set_visible(bool(rules))
        for seq, output in sorted(rules.items(), key=lambda pair: pair[::-1]):
            alias = Gtk.Button(icon_name="list-add-symbolic", css_classes=["flat"])
            alias.set_tooltip_text(f"Add another spelling for {output}")
            alias.connect("clicked", lambda _, ch=output: self.open_editor(output=ch))
            remove = Gtk.Button(icon_name="user-trash-symbolic", css_classes=["flat"])
            remove.set_tooltip_text(f"Remove {seq} → {output}")
            remove.connect("clicked", lambda _, s=seq: self.remove_rule(s))
            self.rows.append(mapping_row(output, seq, "", lambda s=seq: self.open_editor(s),
                                         alias, remove))

    def remove_rule(self, sequence: str) -> None:
        self.session.remove_typing_rule(sequence)
        self.changed()

    def open_editor(self, original: str | None = None, output: str = "", example: str = "") -> None:
        root = self.get_root()
        dialog = RuleEditor(self, original, output)
        if isinstance(root, Gtk.Window):
            dialog.set_transient_for(root)
        if example:
            dialog.sequence.set_text(example)
        dialog.present()


class RuleEditor(Gtk.Window):
    def __init__(self, card: TypingRulesCard, original: str | None, output: str):
        super().__init__(title="Edit typing rule" if original else "Add typing rule",
                         modal=True, default_width=420, destroy_with_parent=True)
        self.card = card
        self.original = original
        self.rules = card.session.get_typing_rules()
        self.layout = card.session.to_layout_dict()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10,
                      margin_top=16, margin_bottom=16, margin_start=16, margin_end=16)
        self.set_child(box)
        self.sequence = Gtk.Entry(placeholder_text="bwa", text=original or "")
        # Enter physical key names even when GeezKey is active.
        self.sequence.get_delegate().set_property("im-module", "gtk-im-context-simple")
        box.append(Gtk.Label(label="Keys to type (case-sensitive)", xalign=0, wrap=True))
        box.append(self.sequence)
        box.append(Gtk.Label(label="Character", xalign=0))
        row = Gtk.Box(spacing=8)
        self.output = Gtk.Entry(text=self.rules.get(original, output), hexpand=True,
                                placeholder_text="Type or paste a character")
        self.output.set_width_chars(8)
        row.append(self.output)
        pick = Gtk.Button(label="Choose…")
        pick.connect("clicked", self._choose)
        row.append(pick)
        box.append(row)
        self.hint = Gtk.Label(xalign=0, wrap=True, max_width_chars=38)
        box.append(self.hint)
        self.hint.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        actions = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: self.close())
        actions.append(cancel)
        self.apply = Gtk.Button(label="Update rule" if original else "Add rule")
        self.apply.add_css_class("suggested-action")
        self.apply.connect("clicked", self._apply)
        actions.append(self.apply)
        box.append(actions)
        controller = Gtk.EventControllerKey()
        controller.connect("key-pressed", self._on_key)
        self.add_controller(controller)
        self.sequence.connect("changed", self._preview)
        self.output.connect("changed", self._preview)
        self._preview()

    def _on_key(self, _controller, key, _code, _state):
        if key == Gdk.KEY_Escape:
            self.close()
            return True
        return False

    def _choose(self, *_):
        SingleLetterPickerDialog(self, 0, None, self.output.set_text).present()

    def _preview(self, *_):
        seq, char = self.sequence.get_text(), self.output.get_text()
        error = sequence_error(seq, self.card.session.get_break_key())
        if seq in self.rules and seq != self.original:
            error = f"{seq} already types {self.rules[seq]}. Edit that rule instead."
        self.hint.remove_css_class("error")
        self.apply.set_sensitive(False)
        if error:
            self.hint.set_text(error)
            if seq:
                self.hint.add_css_class("error")
            return
        engine = ComposeEngine(self.layout)
        current = ""
        for symbol in seq:
            action = engine.process_key(*EVENTS[symbol])
            current += action.commit_text or ""
            if not action.consumed:
                current += symbol
        current += engine.commit_pending().commit_text or ""
        valid = len(char) == 1 and char.isprintable() and not char.isspace()
        lines = [f"{seq} currently types {current}."]
        if valid:
            lines.append(f"After saving, {seq} will type {char}.")
        elif char:
            lines.append("Enter a single visible character.")
        shared = [s for s in overlaps(seq, self.rules) if s != self.original]
        if shared:
            lines.append(f"Overlaps with {', '.join(shared)}. The longest matching spelling wins.")
        self.hint.set_text(" ".join(lines))
        self.apply.set_sensitive(valid)

    def _apply(self, *_):
        ok, message = self.card.session.set_typing_rule(
            self.sequence.get_text(), self.output.get_text(), self.original,
        )
        if not ok:
            self.hint.set_text(message)
            self.hint.add_css_class("error")
            return
        self.card.changed()
        self.close()
