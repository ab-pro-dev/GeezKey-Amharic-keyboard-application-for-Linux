"""Tests for Step L6: sticky save bar, Ctrl+S, save toast, and polish fixes."""

from __future__ import annotations

from pathlib import Path
import pytest
import re

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gtk

from geezkey.app.assignments_page import AssignmentsPage
from geezkey.core.config_manager import ConfigManager
from geezkey.core.layout_manager import install_bundled_v2_layout


def _make_cm(tmp_path: Path) -> ConfigManager:
    cm = ConfigManager(tmp_path / "cfg")
    cm.ensure_initialized()
    install_bundled_v2_layout(cm, "vowel")
    return cm


def _rel_luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]

    def lin(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def _contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    l1 = _rel_luminance(fg_hex)
    l2 = _rel_luminance(bg_hex)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.gtk
def test_save_bar_hidden_when_clean_and_shown_for_all_three_cards(tmp_path: Path) -> None:
    cm = _make_cm(tmp_path)
    page = AssignmentsPage(cm, layout_key="vowel")

    # Hidden when clean
    assert page.save_bar_revealer.get_reveal_child() is False
    assert page.bar_btn_save.get_sensitive() is False
    assert page.bar_btn_discard.get_sensitive() is False

    # 1. Change in key editor
    page.v2_session.clear("base", "KEY_B")
    page._v2_refresh_all()
    assert page.save_bar_revealer.get_reveal_child() is True
    assert page.bar_btn_save.get_sensitive() is True

    page.discard_changes()
    assert page.save_bar_revealer.get_reveal_child() is False

    # 2. Change in Vowel keys card
    ok, _, _ = page.v2_session.set_vowel_sequence(7, ["KEY_O", "KEY_O"])
    assert ok is True
    page._v2_refresh_all()
    assert page.save_bar_revealer.get_reveal_child() is True

    page.discard_changes()
    assert page.save_bar_revealer.get_reveal_child() is False

    # 3. Change in Consonant sequences card
    ok, _ = page.v2_session.remove_consonant_sequence(0)
    assert ok is True
    page._v2_refresh_all()
    assert page.save_bar_revealer.get_reveal_child() is True

    # Hidden after Save
    page._on_v2_save_clicked()
    assert page.save_bar_revealer.get_reveal_child() is False
    assert page.status_banner.get_visible() is False


@pytest.mark.gtk
def test_ctrl_s_saves_and_tooltip_and_toast(tmp_path: Path) -> None:
    cm = _make_cm(tmp_path)
    page = AssignmentsPage(cm, layout_key="vowel")

    assert "Ctrl+S" in (page.btn_save.get_tooltip_text() or "")
    assert "Ctrl+S" in (page.bar_btn_save.get_tooltip_text() or "")

    # Clean: Ctrl+S does nothing
    assert page.handle_save_shortcut() is False

    # Dirty: Ctrl+S key event saves and hides bar
    page.v2_session.set_break_key(None)
    page._v2_refresh_all()
    assert page.save_bar_revealer.get_reveal_child() is True

    handled = page._on_page_key_pressed(None, Gdk.KEY_s, 0, int(Gdk.ModifierType.CONTROL_MASK))
    assert handled is True
    assert page.v2_session.is_dirty is False
    assert page.save_bar_revealer.get_reveal_child() is False
    assert page.status_banner.get_visible() is False
    assert page.save_fallback_toast.get_visible() is True
    assert page.save_fallback_toast.get_text() == "Saved. Applies when you click into a text field."


@pytest.mark.gtk
def test_bottom_padding_and_remove_button_soft_style(tmp_path: Path) -> None:
    cm = _make_cm(tmp_path)
    page = AssignmentsPage(cm, layout_key="vowel")
    page.set_available_width(360)

    # Scrolled content has bottom margin >= 56 so bar never covers the last card
    node = page.v2_scrolled.get_child()
    while hasattr(node, "get_child") and node.get_child() is not None and not isinstance(node, Gtk.Box):
        node = node.get_child()
    assert node.get_margin_bottom() >= 56

    # Remove buttons in Consonant sequences card use destructive-soft
    def find_buttons(w: Gtk.Widget) -> list[Gtk.Button]:
        res: list[Gtk.Button] = []
        if isinstance(w, Gtk.Button):
            res.append(w)
        c = w.get_first_child()
        while c is not None:
            res.extend(find_buttons(c))
            c = c.get_next_sibling()
        return res

    rm_btns = [b for b in find_buttons(page.consonant_sequences_card) if b.get_label() == "Remove"]
    assert len(rm_btns) >= 2
    for b in rm_btns:
        assert "destructive-soft" in b.get_css_classes()
        assert "destructive-action" not in b.get_css_classes()


def test_modifier_key_contrast_at_least_4_5_in_both_themes() -> None:
    css = Path(__file__).resolve().parent.parent / "src" / "geezkey" / "app" / "style.css"
    text = css.read_text(encoding="utf-8")

    light_m = re.search(
        r"window\.light \.key-modifier\s*\{[^}]*background-color:\s*(#[0-9A-Fa-f]{6});[^}]*color:\s*(#[0-9A-Fa-f]{6});",
        text,
        re.S,
    )
    dark_m = re.search(
        r"window\.dark \.key-modifier\s*\{[^}]*background-color:\s*(#[0-9A-Fa-f]{6});[^}]*color:\s*(#[0-9A-Fa-f]{6});",
        text,
        re.S,
    )
    assert light_m is not None
    assert dark_m is not None

    light_ratio = _contrast_ratio(light_m.group(2), light_m.group(1))
    dark_ratio = _contrast_ratio(dark_m.group(2), dark_m.group(1))
    assert light_ratio >= 4.5, f"Light modifier contrast {light_ratio:.2f} < 4.5"
    assert dark_ratio >= 4.5, f"Dark modifier contrast {dark_ratio:.2f} < 4.5"
