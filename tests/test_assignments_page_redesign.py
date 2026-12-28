"""Unit tests for GeezKey UI step D3 Key Assignments page redesign."""

import json
from pathlib import Path
from typing import Any

import pytest
import gi

gi.require_version("Gtk", "4.0")
try:
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    HAS_ADW = True
except (ValueError, ImportError):
    HAS_ADW = False

from gi.repository import Gtk

from geezkey.app.assignments_page import (
    MIN_LABEL_SIZE_CORNER_PX,
    MIN_LABEL_SIZE_MODIFIER_PX,
    MIN_LABEL_SIZE_VOWEL_PX,
    AssignmentsPage,
    calc_label_font_size,
    get_v2_key_shortcuts,
)
from geezkey.core.config_manager import ConfigManager
from geezkey.core.validation import ALLOWED_KEYS


@pytest.fixture
def test_cm(tmp_path: Path) -> ConfigManager:
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    return cm


def test_get_v2_key_shortcuts_formula(test_cm: ConfigManager) -> None:
    layout_data, _ = test_cm.load_layout("vowel")
    shortcuts = get_v2_key_shortcuts(layout_data, "KEY_B", "B")
    assert shortcuts == ["b+e", "b+u", "b+i", "b+a", "b+e+e", "b", "b+o"]


@pytest.mark.gtk
def test_key_states_classes(test_cm: ConfigManager) -> None:
    page = AssignmentsPage(test_cm, layout_key="vowel")

    # 1. Vowel keys marked key-fixed (check via v2_session rules, not hardcoded)
    from geezkey.core.vowels import get_all_vowel_keys
    for v_evdev in get_all_vowel_keys(page.v2_session.to_layout_dict()):
        btn, _, _ = page._key_button_map[v_evdev]
        classes = btn.get_css_classes()
        assert "key-fixed" in classes, f"{v_evdev} should have class key-fixed"

    # 2. Modifiers marked key-modifier
    def find_buttons(w: Gtk.Widget) -> list[Gtk.Button]:
        res = []
        if isinstance(w, Gtk.Button):
            res.append(w)
        c = w.get_first_child()
        while c:
            res.extend(find_buttons(c))
            c = c.get_next_sibling()
        return res

    all_btns = find_buttons(page.kb_box)
    modifier_btns = [b for b in all_btns if "key-modifier" in b.get_css_classes()]
    assert len(modifier_btns) >= 8  # Tab, Caps, Shift, Ctrl, Alt, Super, Backspace, Enter, Space

    # 3. Assigned key marked key-assigned
    btn_b, _, lbl_b = page._key_button_map["KEY_B"]
    assert "key-assigned" in btn_b.get_css_classes()
    assert "በ" in lbl_b.get_text()

    # 4. Unassigned key on shift layer marked key-empty
    page._current_layer = "shift"
    page._v2_refresh_keyboard_view()
    btn_shift_b, _, _ = page._key_button_map["KEY_B"]
    assert "key-empty" in btn_shift_b.get_css_classes()


@pytest.mark.gtk
def test_save_discard_disabled_until_dirty(test_cm: ConfigManager) -> None:
    page = AssignmentsPage(test_cm, layout_key="vowel")
    assert page.btn_save.get_sensitive() is False
    assert page.btn_discard.get_sensitive() is False
    assert page.unsaved_indicator.get_visible() is False

    # Modify a key
    page._current_layer = "base"
    page._v2_on_key_clicked("KEY_B", "B")
    page.v2_session.clear("base", "KEY_B")
    page._v2_refresh_all()

    assert page.btn_save.get_sensitive() is True
    assert page.btn_discard.get_sensitive() is True
    assert page.unsaved_indicator.get_visible() is True

    # Discard changes
    page.discard_changes()
    assert page.btn_save.get_sensitive() is False
    assert page.btn_discard.get_sensitive() is False
    assert page.unsaved_indicator.get_visible() is False


@pytest.mark.gtk
def test_editor_card_title_badge_tiles(test_cm: ConfigManager) -> None:
    page = AssignmentsPage(test_cm, layout_key="vowel")

    # Select KEY_B
    page._current_layer = "base"
    page._v2_on_key_clicked("KEY_B", "B")

    # Title must be "Key B", no technical "KEY_B"
    assert page.v2_key_title.get_text() == "Key B"
    assert page.v2_layer_badge.get_text() == "Normal layer"
    assert page.v2_subtitle_char.get_text() == "በ"

    # Verify the 8 form tiles
    tile_shortcuts = []
    tile_chars = []
    child = page.v2_forms_box.get_first_child()
    while child:
        # child is FlowBoxChild containing Button
        btn = child.get_child()
        box = btn.get_child()
        lbl_sc = box.get_first_child()
        lbl_c = lbl_sc.get_next_sibling()
        tile_shortcuts.append(lbl_sc.get_text())
        tile_chars.append(lbl_c.get_text())
        child = child.get_next_sibling()

    assert len(tile_shortcuts) == 8
    assert tile_shortcuts == ["b+e", "b+u", "b+i", "b+a", "b+e+e", "b", "b+o", "b+u+a"]
    assert tile_chars == ["በ", "ቡ", "ቢ", "ባ", "ቤ", "ብ", "ቦ", "ቧ"]


@pytest.mark.gtk
def test_fixed_vowel_key_click(test_cm: ConfigManager) -> None:
    page = AssignmentsPage(test_cm, layout_key="vowel")
    # Click vowel KEY_A -> jumps to Vowel keys card row, does not open consonant editor
    page._v2_on_key_clicked("KEY_A", "A")

    assert page.v2_editor_container.get_visible() is False
    assert page.vowel_keys_card.get_visible() is True


@pytest.mark.gtk
def test_key_label_font_sizes_never_below_minimums(test_cm: ConfigManager) -> None:
    page = AssignmentsPage(test_cm, layout_key="vowel")

    for test_width in [360, 650, 1200]:
        page.set_available_width(test_width)
        all_sizes = page.get_all_key_label_font_sizes()
        assert len(all_sizes) > 0

        for key_name, label_type, font_sz in all_sizes:
            if label_type == "modifier":
                assert font_sz >= MIN_LABEL_SIZE_MODIFIER_PX, (
                    f"Modifier key {key_name} font size {font_sz} < {MIN_LABEL_SIZE_MODIFIER_PX}"
                )
            elif label_type == "corner":
                assert font_sz >= MIN_LABEL_SIZE_CORNER_PX, (
                    f"Corner letter {key_name} font size {font_sz} < {MIN_LABEL_SIZE_CORNER_PX}"
                )
            elif label_type == "vowel":
                assert font_sz >= MIN_LABEL_SIZE_VOWEL_PX, (
                    f"Vowel label on {key_name} font size {font_sz} < {MIN_LABEL_SIZE_VOWEL_PX}"
                )


@pytest.mark.gtk
def test_info_card_removed_and_legend_updated(test_cm: ConfigManager) -> None:
    page = AssignmentsPage(test_cm, layout_key="vowel")

    # 1. Info card should NOT exist anywhere in the page
    def find_info_cards(w: Gtk.Widget) -> list[Gtk.Widget]:
        res = []
        if "info-card" in w.get_css_classes():
            res.append(w)
        c = w.get_first_child()
        while c:
            res.extend(find_info_cards(c))
            c = c.get_next_sibling()
        return res

    assert len(find_info_cards(page)) == 0

    # 2. Legend must contain "Fixed vowel (A, U, I, E, O)"
    def find_labels(w: Gtk.Widget) -> list[str]:
        res = []
        if isinstance(w, Gtk.Label):
            res.append(w.get_text())
        c = w.get_first_child()
        while c:
            res.extend(find_labels(c))
            c = c.get_next_sibling()
        return res

    all_labels = find_labels(page)
    assert any(lbl == "Vowel key" for lbl in all_labels)
    assert not any("Fixed in vowel mode" in lbl for lbl in all_labels)


@pytest.mark.gtk
def test_empty_state_card_placement(test_cm: ConfigManager) -> None:
    page = AssignmentsPage(test_cm, layout_key="vowel")
    # Empty state card should be START aligned with no vexpand
    assert page.v2_placeholder.get_valign() == Gtk.Align.START
    assert page.v2_placeholder.get_vexpand() is False


@pytest.mark.gtk
def test_fixed_vowel_key_lock_icon(test_cm: ConfigManager) -> None:
    page = AssignmentsPage(test_cm, layout_key="vowel")
    btn_a, _, lbl_a = page._key_button_map["KEY_A"]
    assert "key-fixed" in btn_a.get_css_classes()
    assert "vowel" in lbl_a.get_text()


@pytest.mark.gtk
def test_add_eighth_form_from_picker_and_save(test_cm: ConfigManager) -> None:
    from geezkey.app.letter_picker_dialog import SingleLetterPickerDialog
    from geezkey.app.vowel_guide import get_quick_guide_data

    page = AssignmentsPage(test_cm, layout_key="vowel")
    page._v2_on_key_clicked("KEY_W", "W")
    tile = page.v2_forms_box.get_child_at_index(7).get_child()
    assert tile.get_child().get_last_child().get_text() == "＋"
    tile.emit("clicked")
    picker = next(w for w in Gtk.Window.list_toplevels() if isinstance(w, SingleLetterPickerDialog))
    try:
        assert picker.form_index == 8
        picker.search_entry.set_text("ቧ")
        picker._update_syllables()
        row = picker.results_box.get_first_child().get_last_child()
        row.get_child_at_index(7).get_child().emit("clicked")
        page._on_v2_save_clicked()
        saved, result = test_cm.load_layout("vowel")
        assert result.ok
        assert saved["layers"]["base"]["KEY_W"][7] == "ቧ"
        assert get_quick_guide_data(saved, "w")[-1] == ("w+u+a", "ቧ")
    finally:
        picker.destroy()


@pytest.mark.gtk
def test_typing_rules_editor(test_cm: ConfigManager) -> None:
    from geezkey.app.typing_rules_card import RuleEditor
    from geezkey.app.vowel_guide import get_quick_guide_data

    page = AssignmentsPage(test_cm, layout_key="vowel")
    card = page.typing_rules_card
    editor = RuleEditor(card, None, "ቧ")
    editor.sequence.set_text("bwa")
    assert editor.apply.get_sensitive()
    assert "ብዋ" in editor.hint.get_text()
    editor.apply.emit("clicked")
    assert page.has_unsaved_changes()
    alias = RuleEditor(card, None, "ቧ")
    alias.sequence.set_text("bwa")
    assert not alias.apply.get_sensitive()
    assert "already" in alias.hint.get_text()
    alias.sequence.set_text("bw")
    assert "longest" in alias.hint.get_text()
    alias.apply.emit("clicked")
    edit = RuleEditor(card, "bw", "")
    edit.sequence.set_text("ba")
    edit.apply.emit("clicked")
    page._on_v2_save_clicked()
    saved, result = test_cm.load_layout("vowel")
    assert result.ok
    assert saved["typing_rules"] == {"bwa": "ቧ", "ba": "ቧ"}
    guide = dict(get_quick_guide_data(saved, "b"))
    assert guide["b+w+a"] == guide["b+a"] == "ቧ"
    card.remove_rule("ba")
    page.discard_changes()
    assert page.v2_session.get_typing_rules() == saved["typing_rules"]


@pytest.mark.gtk
def test_every_form_accepts_a_custom_character(test_cm: ConfigManager) -> None:
    from geezkey.app.letter_picker_dialog import SingleLetterPickerDialog

    page = AssignmentsPage(test_cm, layout_key="vowel")
    page._v2_on_key_clicked("KEY_B", "B")
    page.v2_forms_box.get_child_at_index(2).get_child().emit("clicked")
    picker = next(w for w in Gtk.Window.list_toplevels() if isinstance(w, SingleLetterPickerDialog))
    try:
        assert picker.form_index == 3
        picker.entry_char.set_text("፩፪")
        apply = picker.entry_char.get_next_sibling()
        assert not apply.get_sensitive()
        picker.entry_char.set_text("፩")
        apply.emit("clicked")
        assert page.v2_session.get_entry("base", "KEY_B") == list("በቡ፩ባቤብቦ")
    finally:
        picker.destroy()


@pytest.mark.gtk
def test_assignment_sections_share_draft_and_save_bar(test_cm: ConfigManager) -> None:
    page = AssignmentsPage(test_cm, layout_key="vowel")
    assert page.sections.get_visible_child_name() == "keys"
    page._v2_on_key_clicked("KEY_F", "F")
    page._on_v2_clear_key_clicked()
    page.sections.set_visible_child_name("rules")
    page.set_narrow_mode(True)
    assert page.section_picker.get_selected() == 1
    assert page.section_picker.get_visible() and not page.tabs.get_visible()
    page.section_picker.set_selected(3)
    assert page.sections.get_visible_child_name() == "consonants"
    assert page.v2_session.get_entry("base", "KEY_F") is None
    assert page.btn_save is page.bar_btn_save
    assert page.save_bar_revealer.get_reveal_child()
    page.discard_changes()
    assert page.v2_session.get_entry("base", "KEY_F")
    assert not page.save_bar_revealer.get_reveal_child()
    page._v2_on_key_clicked("KEY_A", "A")
    assert page.sections.get_visible_child_name() == "vowels"
    assert page.vowel_list.get_row_at_index(3).has_css_class("assignment-highlight")


@pytest.mark.gtk
def test_vowel_swap_requires_confirmation(test_cm: ConfigManager) -> None:
    from geezkey.app.sequence_editor import SequenceEditor

    page = AssignmentsPage(test_cm, layout_key="vowel")
    edit = SequenceEditor.vowel(page, "consonants", 1, "e", "h", "ሀ")
    edit.entry.set_text("u")
    edit.apply_button.emit("clicked")
    assert edit.apply_button.get_label() == "Swap"
    assert not page.has_unsaved_changes()
    edit.entry.set_text("abcd")
    assert not edit.apply_button.get_sensitive()
    edit.entry.set_text("u")
    assert edit.apply_button.get_label() == "Apply"
    edit.apply_button.emit("clicked")
    edit.apply_button.emit("clicked")
    assert page.v2_session.get_vowel_sequences()[1] == ["KEY_U"]
    assert page.v2_session.get_vowel_sequences()[2] == ["KEY_E"]


@pytest.mark.gtk
@pytest.mark.parametrize("layer", ["normal", "shift"])
def test_standalone_edit_changes_only_its_table(test_cm: ConfigManager, layer: str) -> None:
    from geezkey.app.sequence_editor import SequenceEditor

    page = AssignmentsPage(test_cm, layout_key="vowel")
    page.vowel_mode.set_selected(1 if layer == "normal" else 2)
    other = "normal" if layer == "shift" else "shift"
    before = page.v2_session.get_standalone_table(other)
    edit = SequenceEditor.vowel(page, layer, 1, "e", "", "አ")
    edit.entry.set_text("")
    edit.apply_button.emit("clicked")
    assert not page.v2_session.get_standalone_table(layer)["sequences"].get("1")
    assert page.v2_session.get_standalone_table(other) == before
    assert page.has_unsaved_changes()


@pytest.mark.gtk
def test_consonant_edit_retains_shift_target(test_cm: ConfigManager) -> None:
    from geezkey.app.sequence_editor import SequenceEditor

    page = AssignmentsPage(test_cm, layout_key="vowel")
    target = page.v2_session.get_consonant_sequences()[1]["target"]
    edit = SequenceEditor.consonant(page, 1)
    edit.entry.set_text("z")
    assert not edit.apply_button.get_sensitive()
    edit.entry.set_text("zh")
    edit.apply_button.emit("clicked")
    assert page.v2_session.get_consonant_sequences()[1] == {
        "target": target, "keys": ["KEY_Z", "KEY_H"]
    }
