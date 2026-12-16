"""Letter and family picker dialogs for GeezKey layout v2 editor.

Provides Libadwaita / GTK dialogs for selecting Ethiopic families, single syllables,
and Ethiopic punctuation characters.
Strictly adheres to security rules: never logs, prints, or records typed text.
"""

from __future__ import annotations

import unicodedata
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

from geezkey.core.ethiopic_chart import EthiopicFamily, families, search_families

# Ethiopic punctuation characters U+1360 to U+1368
ETHIOPIC_PUNCTUATION_ENTRIES: list[tuple[str, str]] = [
    (chr(cp), unicodedata.name(chr(cp)))
    for cp in range(0x1360, 0x1369)
]


class FamilyPickerDialog(Gtk.Window):
    """Dialog for searching and picking an entire 7-form Ethiopic family."""

    def __init__(
        self,
        parent_window: Gtk.Window | None,
        on_select: Callable[[list[str]], None],
        **kwargs: Any,
    ) -> None:
        super().__init__(
            title="Choose Ethiopic Family",
            modal=True,
            transient_for=parent_window,
            **kwargs,
        )
        self.set_default_size(360, 480)
        self.set_size_request(300, 360)
        self.on_select = on_select

        # Escape key controller
        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.connect("key-pressed", self._on_key_pressed)
        self.add_controller(key_ctrl)

        self._build_ui()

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

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_margin_top(12)
        content.set_margin_bottom(12)
        content.set_margin_start(16)
        content.set_margin_end(16)
        content.set_vexpand(True)

        hint = Gtk.Label(
            label="Search by Latin name (e.g. 'sh', 'ts', 'b') and select a family.",
            halign=Gtk.Align.START,
        )
        hint.add_css_class("dim-label")
        hint.set_wrap(True)
        content.append(hint)

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Search families (e.g. sh, ts, b)...")
        self.search_entry.connect("search-changed", lambda _: self._update_list())
        content.append(self.search_entry)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_hexpand(True)
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        self.list_box = Gtk.ListBox()
        self.list_box.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.list_box.add_css_class("boxed-list")
        self.list_box.connect("row-activated", self._on_row_activated)
        scrolled.set_child(self.list_box)

        content.append(scrolled)
        self.set_child(content)

        self._update_list()

    def _update_list(self) -> None:
        while child := self.list_box.get_first_child():
            self.list_box.remove(child)

        query = self.search_entry.get_text().strip()
        matched = search_families(query)

        for fam in matched:
            row = Gtk.ListBoxRow()
            row._family_forms = fam.forms[:7]

            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
            box.set_margin_top(8)
            box.set_margin_bottom(8)
            box.set_margin_start(12)
            box.set_margin_end(12)

            name_lbl = Gtk.Label(label=fam.latin_name)
            name_lbl.set_size_request(40, -1)
            name_lbl.set_halign(Gtk.Align.START)
            name_lbl.add_css_class("heading")

            forms_str = "   ".join(fam.forms[:7])
            forms_lbl = Gtk.Label(label=forms_str)
            forms_lbl.set_halign(Gtk.Align.START)
            forms_lbl.set_wrap(True)
            forms_lbl.add_css_class("title-3")
            forms_lbl.add_css_class("ethiopic")

            box.append(name_lbl)
            box.append(forms_lbl)
            row.set_child(box)
            self.list_box.append(row)

    def _on_row_activated(self, _list_box: Gtk.ListBox, row: Gtk.ListBoxRow) -> None:
        forms = getattr(row, "_family_forms", None)
        if forms:
            self.on_select(forms)
            self.close()


class SingleLetterPickerDialog(Gtk.Window):
    """Dialog for picking a single syllable (form) either from current family or via search."""

    def __init__(
        self,
        parent_window: Gtk.Window | None,
        form_index: int,
        current_family_forms: list[str] | None,
        on_select: Callable[[str], None],
        **kwargs: Any,
    ) -> None:
        super().__init__(
            title=f"Choose Form {form_index} Letter",
            modal=True,
            transient_for=parent_window,
            **kwargs,
        )
        self.set_default_size(360, 480)
        self.set_size_request(300, 360)
        self.form_index = form_index
        self.current_family_forms = current_family_forms or []
        self.on_select = on_select

        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.connect("key-pressed", self._on_key_pressed)
        self.add_controller(key_ctrl)

        self._build_ui()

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

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_margin_top(12)
        content.set_margin_bottom(12)
        content.set_margin_start(16)
        content.set_margin_end(16)
        content.set_vexpand(True)

        # Section 1: Current family forms
        if self.current_family_forms:
            fam_title = Gtk.Label(label="Current Family Letters:", halign=Gtk.Align.START)
            fam_title.add_css_class("heading")
            fam_title.set_wrap(True)
            content.append(fam_title)

            forms_box = Gtk.FlowBox()
            forms_box.set_selection_mode(Gtk.SelectionMode.NONE)
            forms_box.set_max_children_per_line(7)
            forms_box.set_min_children_per_line(1)
            forms_box.set_column_spacing(4)
            forms_box.set_row_spacing(4)
            forms_box.set_halign(Gtk.Align.CENTER)
            for i, ch in enumerate(self.current_family_forms[:7], start=1):
                btn = Gtk.Button()
                btn.set_size_request(36, 36)
                btn_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
                btn_box.set_valign(Gtk.Align.CENTER)
                lbl_idx = Gtk.Label(label=str(i))
                lbl_idx.add_css_class("dim-label")
                lbl_ch = Gtk.Label(label=ch)
                lbl_ch.add_css_class("title-3")
                lbl_ch.add_css_class("ethiopic")
                btn_box.append(lbl_idx)
                btn_box.append(lbl_ch)
                btn.set_child(btn_box)

                if i == self.form_index:
                    btn.add_css_class("suggested-action")

                btn.connect("clicked", lambda _, c=ch: self._pick_char(c))
                forms_box.append(btn)
            content.append(forms_box)

        # Section 2: Search any syllable
        search_title = Gtk.Label(
            label="Search Any Syllable by Latin Name:", halign=Gtk.Align.START
        )
        search_title.add_css_class("heading")
        search_title.set_wrap(True)
        content.append(search_title)

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Search syllables (e.g. sha, tsu, be)...")
        self.search_entry.connect("search-changed", lambda _: self._update_syllables())
        content.append(self.search_entry)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_hexpand(True)
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        self.results_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.results_box.set_margin_top(4)
        scrolled.set_child(self.results_box)
        content.append(scrolled)

        self.set_child(content)

        self._update_syllables()

    def _update_syllables(self) -> None:
        while child := self.results_box.get_first_child():
            self.results_box.remove(child)

        query = self.search_entry.get_text().strip().lower()

        # Find matching families and syllables
        all_fams = families()
        matching_fams: list[EthiopicFamily] = []
        if not query:
            matching_fams = all_fams[:10]  # Show first 10 families as preview
        else:
            matching_fams = search_families(query)
            if not matching_fams:
                # Syllable name search: check Unicode name
                for fam in all_fams:
                    for ch in fam.forms:
                        try:
                            unm = unicodedata.name(ch).lower()
                            if query in unm:
                                if fam not in matching_fams:
                                    matching_fams.append(fam)
                        except ValueError:
                            pass

        for fam in matching_fams:
            fam_group = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            fam_lbl = Gtk.Label(label=f"Family: {fam.latin_name}", halign=Gtk.Align.START)
            fam_lbl.add_css_class("dim-label")
            fam_lbl.set_wrap(True)
            fam_group.append(fam_lbl)

            btn_row = Gtk.FlowBox()
            btn_row.set_selection_mode(Gtk.SelectionMode.NONE)
            btn_row.set_max_children_per_line(7)
            btn_row.set_min_children_per_line(1)
            btn_row.set_column_spacing(4)
            btn_row.set_row_spacing(4)
            for idx, ch in enumerate(fam.forms[:7], start=1):
                btn = Gtk.Button()
                btn.set_size_request(36, 36)
                bbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
                bbox.set_valign(Gtk.Align.CENTER)
                l_idx = Gtk.Label(label=str(idx))
                l_idx.add_css_class("dim-label")
                l_ch = Gtk.Label(label=ch)
                l_ch.add_css_class("title-4")
                l_ch.add_css_class("ethiopic")
                bbox.append(l_idx)
                bbox.append(l_ch)
                btn.set_child(bbox)
                btn.connect("clicked", lambda _, c=ch: self._pick_char(c))
                btn_row.append(btn)

            fam_group.append(btn_row)
            self.results_box.append(fam_group)

    def _pick_char(self, char: str) -> None:
        self.on_select(char)
        self.close()


class DirectEntryPickerDialog(Gtk.Window):
    """Dialog for choosing direct-entry characters (Ethiopic punctuation or single char)."""

    def __init__(
        self,
        parent_window: Gtk.Window | None,
        current_char: str | None,
        on_select: Callable[[str], None],
        **kwargs: Any,
    ) -> None:
        super().__init__(
            title="Choose Direct Character",
            modal=True,
            transient_for=parent_window,
            **kwargs,
        )
        self.set_default_size(360, 480)
        self.set_size_request(300, 360)
        self.current_char = current_char
        self.on_select = on_select

        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.connect("key-pressed", self._on_key_pressed)
        self.add_controller(key_ctrl)

        self._build_ui()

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

        content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        content.set_margin_top(12)
        content.set_margin_bottom(12)
        content.set_margin_start(16)
        content.set_margin_end(16)
        content.set_vexpand(True)

        punc_title = Gtk.Label(
            label="Ethiopic Punctuation (U+1360 to U+1368):", halign=Gtk.Align.START
        )
        punc_title.add_css_class("heading")
        punc_title.set_wrap(True)
        content.append(punc_title)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_hexpand(True)
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        list_box = Gtk.ListBox()
        list_box.set_selection_mode(Gtk.SelectionMode.SINGLE)
        list_box.add_css_class("boxed-list")

        for ch, name in ETHIOPIC_PUNCTUATION_ENTRIES:
            row = Gtk.ListBoxRow()
            row._char = ch
            rbox = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
            rbox.set_margin_top(8)
            rbox.set_margin_bottom(8)
            rbox.set_margin_start(12)
            rbox.set_margin_end(12)

            ch_lbl = Gtk.Label(label=ch)
            ch_lbl.set_size_request(36, -1)
            ch_lbl.add_css_class("title-2")
            ch_lbl.add_css_class("ethiopic")

            cp_val = f"U+{ord(ch):04X}"
            desc_lbl = Gtk.Label(label=f"{name} ({cp_val})", halign=Gtk.Align.START)
            desc_lbl.set_wrap(True)
            desc_lbl.set_hexpand(True)

            rbox.append(ch_lbl)
            rbox.append(desc_lbl)
            row.set_child(rbox)
            list_box.append(row)

        list_box.connect("row-activated", self._on_row_activated)
        scrolled.set_child(list_box)
        content.append(scrolled)

        # Custom single-character text entry
        custom_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        custom_box.append(Gtk.Label(label="Or custom character:"))
        self.entry_char = Gtk.Entry()
        self.entry_char.set_max_length(1)
        self.entry_char.set_width_chars(4)
        if self.current_char:
            self.entry_char.set_text(self.current_char)
        custom_box.append(self.entry_char)

        btn_apply = Gtk.Button(label="Apply")
        btn_apply.add_css_class("accent")
        btn_apply.connect("clicked", lambda _: self._on_apply_custom())
        custom_box.append(btn_apply)

        content.append(custom_box)
        self.set_child(content)

    def _on_row_activated(self, _list_box: Gtk.ListBox, row: Gtk.ListBoxRow) -> None:
        ch = getattr(row, "_char", None)
        if ch:
            self.on_select(ch)
            self.close()

    def _on_apply_custom(self) -> None:
        text = self.entry_char.get_text().strip()
        if text and len(text) == 1 and not text.isspace():
            self.on_select(text)
            self.close()


class LetterPickerDialog(SingleLetterPickerDialog):
    """General letter picker dialog for picking any Ethiopic syllable or letter."""

    def __init__(
        self,
        parent_window: Gtk.Window | None,
        on_select: Callable[[str], None],
        **kwargs: Any,
    ) -> None:
        super().__init__(
            parent_window=parent_window,
            form_index=1,
            current_family_forms=None,
            on_select=on_select,
            **kwargs,
        )
        self.set_title("Choose Ethiopic Letter")

