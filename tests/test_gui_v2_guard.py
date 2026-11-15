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
    assert key_map["KEY_E"]["shift_char"] == "እ"


def test_layout_edit_session_v2_refuses_editing(v2_layout_data):
    session = LayoutEditSession(v2_layout_data)
    assert session.has_unsaved_changes() is False

    errors = session.set_assignment("KEY_A", "base", "ሀ")
    assert len(errors) == 1
    assert "Editing vowel-mode layout" in errors[0]
    assert session.has_unsaved_changes() is False


def test_layout_page_v2_guard_adw(test_cm, v2_layout_data):
    if not HAS_ADW_REAL:
        pytest.skip("Adw not available")

    import geezkey.app.layout_page as lp_mod
    lp_mod.HAS_ADW = True

    page = LayoutPage(test_cm, layout_data=v2_layout_data)
    child = page.get_first_child()
    banner_found = False
    while child is not None:
        if isinstance(child, Adw.Banner):
            assert child.get_title() == "This layout uses vowel mode. The editor for it arrives in a later version."
            assert child.get_revealed() is True
            banner_found = True
        child = child.get_next_sibling()
    assert banner_found is True

    # Test reload_layout
    page.reload_layout("vowel")
    child = page.get_first_child()
    banner_found_after_reload = False
    while child is not None:
        if isinstance(child, Adw.Banner):
            assert child.get_title() == "This layout uses vowel mode. The editor for it arrives in a later version."
            banner_found_after_reload = True
        child = child.get_next_sibling()
    assert banner_found_after_reload is True


def test_layout_page_v2_guard_gtk_fallback(test_cm, v2_layout_data, monkeypatch):
    import geezkey.app.layout_page as lp_mod
    monkeypatch.setattr(lp_mod, "HAS_ADW", False)

    page = lp_mod.LayoutPage(test_cm, layout_data=v2_layout_data)
    child = page.get_first_child()
    banner_text_found = False
    while child is not None:
        if isinstance(child, Gtk.Label) and child.get_text() == "This layout uses vowel mode. The editor for it arrives in a later version.":
            banner_text_found = True
        child = child.get_next_sibling()
    assert banner_text_found is True


def test_assignments_page_v2_guard_adw(test_cm):
    if not HAS_ADW_REAL:
        pytest.skip("Adw not available")

    import geezkey.app.assignments_page as ap_mod
    ap_mod.HAS_ADW = True

    page = AssignmentsPage(test_cm, layout_key="vowel")
    assert page.btn_save.get_sensitive() is False
    assert page.btn_discard.get_sensitive() is False

    btn, _, _ = page._key_button_map["KEY_B"]
    assert btn.get_sensitive() is False

    # Clicking key does not open edit panel
    page._on_key_clicked({"evdev_name": "KEY_B", "label": "B"})
    assert page.editor_container.get_visible() is False

    # Banner verified
    child = page.get_first_child()
    banner_found = False
    while child is not None:
        if isinstance(child, Adw.Banner):
            assert child.get_title() == "This layout uses vowel mode. The editor for it arrives in a later version."
            banner_found = True
        child = child.get_next_sibling()
    assert banner_found is True

    # Reload layout
    page.reload_layout("vowel")
    assert page.btn_save.get_sensitive() is False
    assert page.btn_discard.get_sensitive() is False


def test_assignments_page_v2_guard_gtk_fallback(test_cm, monkeypatch):
    import geezkey.app.assignments_page as ap_mod
    monkeypatch.setattr(ap_mod, "HAS_ADW", False)

    page = ap_mod.AssignmentsPage(test_cm, layout_key="vowel")
    assert page.btn_save.get_sensitive() is False
    assert page.btn_discard.get_sensitive() is False

    child = page.get_first_child()
    banner_text_found = False
    while child is not None:
        if isinstance(child, Gtk.Label) and child.get_text() == "This layout uses vowel mode. The editor for it arrives in a later version.":
            banner_text_found = True
        child = child.get_next_sibling()
    assert banner_text_found is True
