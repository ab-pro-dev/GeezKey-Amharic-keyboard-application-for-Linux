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
    assert shortcuts == ["b+a", "b+u", "b+i", "b+a+a", "b+e", "b", "b+o"]


def test_key_states_classes(test_cm: ConfigManager) -> None:
    page = AssignmentsPage(test_cm, layout_key="vowel")

    # 1. Vowel keys marked key-fixed (check via v2_session rules, not hardcoded)
    vowels = page.v2_session.to_layout_dict().get("vowels", {})
    for v_evdev in vowels.keys():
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


def test_editor_card_title_badge_tiles(test_cm: ConfigManager) -> None:
    page = AssignmentsPage(test_cm, layout_key="vowel")

    # Select KEY_B
    page._current_layer = "base"
    page._v2_on_key_clicked("KEY_B", "B")

    # Title must be "Key B", no technical "KEY_B"
    assert page.v2_key_title.get_text() == "Key B"
    assert page.v2_layer_badge.get_text() == "Normal layer"
    assert page.v2_subtitle_char.get_text() == "በ"

    # Verify the 7 form tiles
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

    assert len(tile_shortcuts) == 7
    assert tile_shortcuts == ["b+a", "b+u", "b+i", "b+a+a", "b+e", "b", "b+o"]
    assert tile_chars == ["በ", "ቡ", "ቢ", "ባ", "ቤ", "ብ", "ቦ"]


def test_fixed_vowel_key_click(test_cm: ConfigManager) -> None:
    page = AssignmentsPage(test_cm, layout_key="vowel")
    # Click fixed vowel KEY_A
    page._v2_on_key_clicked("KEY_A", "A")

    assert page.v2_fixed_container.get_visible() is True
    assert page.v2_editor_container.get_visible() is False
    assert page.v2_fixed_title.get_text() == "Key A"
    assert page.v2_fixed_badge.get_text() == "Normal layer"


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
    assert any("Fixed vowel (A, U, I, E, O)" in lbl for lbl in all_labels)


def test_empty_state_card_placement(test_cm: ConfigManager) -> None:
    page = AssignmentsPage(test_cm, layout_key="vowel")
    # Empty state card should be START aligned with no vexpand
    assert page.v2_placeholder.get_valign() == Gtk.Align.START
    assert page.v2_placeholder.get_vexpand() is False


def test_fixed_vowel_key_lock_icon(test_cm: ConfigManager) -> None:
    page = AssignmentsPage(test_cm, layout_key="vowel")
    btn_a, _, lbl_a = page._key_button_map["KEY_A"]
    assert "key-fixed" in btn_a.get_css_classes()
    assert hasattr(lbl_a, "_lock_img")
    # Either the lock icon is visible or the fallback text contains a lock
    has_icon = lbl_a._lock_img.get_visible()
    has_glyph = "🔒" in lbl_a.get_text()
    assert has_icon or has_glyph
