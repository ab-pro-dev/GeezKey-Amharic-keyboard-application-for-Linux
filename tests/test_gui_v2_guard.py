"""Unit tests for GUI guard on vowel-mode (schema_version 2) layouts."""

import json
from pathlib import Path
import pytest

from geezkey.app.assignments_page import AssignmentsPage, LayoutEditSession
from geezkey.app.layout_page import LayoutPage, build_keyboard_rows
from geezkey.core.config_manager import ConfigManager
from geezkey.core.layout_v2 import BUNDLED_V2_PATH

import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk

try:
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    HAS_ADW_REAL = True
except (ValueError, ImportError):
    HAS_ADW_REAL = False


@pytest.fixture
def v2_layout_data():
    with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def test_cm(tmp_path: Path, v2_layout_data):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    (cm.layouts_dir / "vowel.json").write_text(
        json.dumps(v2_layout_data, ensure_ascii=False), encoding="utf-8"
    )
    return cm


def test_build_keyboard_rows_with_v2_layout(v2_layout_data):
    rows = build_keyboard_rows(v2_layout_data)
    assert len(rows) == 5
    key_map = {
        key["evdev_name"]: key for row in rows for key in row if key["evdev_name"]
    }
    assert key_map["KEY_B"]["base_char"] == "በ"
    assert key_map["KEY_DOT"]["base_char"] == "።"
    assert key_map["KEY_SEMICOLON"]["shift_char"] == "፡"


def test_layout_edit_session_v2_refuses_editing(v2_layout_data):
    session = LayoutEditSession(v2_layout_data)
    assert session.has_unsaved_changes() is False

    errors = session.set_assignment("KEY_A", "base", "ሀ")
    assert len(errors) == 1
    assert "Editing vowel-mode layout" in errors[0]
    assert session.has_unsaved_changes() is False


@pytest.mark.gtk
def test_layout_page_v1_guard(test_cm):
    v1_data = {"schema_version": 1, "name": "Old", "layers": {"base": {}, "shift": {}}}
    page = LayoutPage(test_cm, layout_data=v1_data)
    child = page.get_first_child()
    guard_found = False
    while child is not None:
        if isinstance(child, Gtk.Label) and "This layout uses the old style and is no longer supported" in child.get_text():
            guard_found = True
        child = child.get_next_sibling()
    assert guard_found is True


@pytest.mark.gtk
def test_assignments_page_v1_guard(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    (cm.layouts_dir / "old.json").write_text(
        json.dumps({"schema_version": 1, "name": "Old", "layers": {"base": {}, "shift": {}}}),
        encoding="utf-8",
    )
    page = AssignmentsPage(cm, layout_key="old")
    child = page.get_first_child()
    guard_found = False
    while child is not None:
        if isinstance(child, Gtk.Label) and "This layout uses the old style and is no longer supported" in child.get_text():
            guard_found = True
        child = child.get_next_sibling()
    assert guard_found is True


@pytest.mark.gtk
def test_layout_page_v2_renders_adw(test_cm, v2_layout_data):
    if not HAS_ADW_REAL:
        pytest.skip("Adw not available")

    import geezkey.app.layout_page as lp_mod
    lp_mod.HAS_ADW = True

    page = LayoutPage(test_cm, layout_data=v2_layout_data)
    # Renders keyboard widget without guard message
    child = page.get_first_child()
    guard_found = False
    while child is not None:
        if isinstance(child, Gtk.Label) and "This layout uses the old style" in child.get_text():
            guard_found = True
        child = child.get_next_sibling()
    assert guard_found is False

    # Test reload_layout with v2
    page.reload_layout("vowel")
    assert page.is_v2 is True


@pytest.mark.gtk
def test_assignments_page_v2_adw(test_cm):
    if not HAS_ADW_REAL:
        pytest.skip("Adw not available")

    import geezkey.app.assignments_page as ap_mod
    ap_mod.HAS_ADW = True

    page = AssignmentsPage(test_cm, layout_key="vowel")
    assert page.btn_save.get_sensitive() is False
    assert page.btn_discard.get_sensitive() is False

    btn, _, _ = page._key_button_map["KEY_B"]
    assert btn.get_sensitive() is True

    # Vowel keys card should be present; fixed-in-vowel-mode note should be removed
    vowel_card_found = False
    fixed_note_found = False

    def check_widget(w):
        nonlocal vowel_card_found, fixed_note_found
        if isinstance(w, Gtk.Label):
            txt = w.get_text()
            if txt == "Vowel keys":
                vowel_card_found = True
            if "fixed in vowel mode" in txt.lower() or "cannot be edited in this version" in txt.lower():
                fixed_note_found = True
        ch = w.get_first_child()
        while ch is not None:
            check_widget(ch)
            ch = ch.get_next_sibling()

    check_widget(page)
    assert vowel_card_found is True
    assert fixed_note_found is False


@pytest.mark.gtk
def test_assignments_page_v2_gtk_fallback(test_cm, monkeypatch):
    import geezkey.app.assignments_page as ap_mod
    monkeypatch.setattr(ap_mod, "HAS_ADW", False)

    page = ap_mod.AssignmentsPage(test_cm, layout_key="vowel")
    assert page.has_unsaved_changes() is False

    child = page.get_first_child()
    fallback_found = False
    while child is not None:
        if isinstance(child, Gtk.Label) and child.get_text() == "This editor needs libadwaita":
            fallback_found = True
        child = child.get_next_sibling()
    assert fallback_found is True
