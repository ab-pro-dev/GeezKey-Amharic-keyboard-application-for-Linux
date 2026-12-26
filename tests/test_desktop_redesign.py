"""Interaction tests for the native desktop practice and layout views."""

import pytest

from geezkey.app.home_page import HAS_ADW, HomePage
from geezkey.app.layout_page import LayoutPage
from geezkey.core.config_manager import ConfigManager

pytestmark = [pytest.mark.gtk, pytest.mark.skipif(not HAS_ADW, reason="Requires Libadwaita")]


@pytest.fixture
def config(tmp_path):
    manager = ConfigManager(tmp_path)
    manager.ensure_initialized()
    return manager


def test_practice_preview_leaves_composition_to_ibus(config):
    from gi.repository import Gdk

    page = HomePage(config_manager=config)
    assert not page.clear_button.get_sensitive()
    for key in "see":
        assert page._preview_key(None, ord(key), 0, 0) is False
    tiles = page.quick_guide_card.tiles
    assert tiles["s+e+e"].has_css_class("matched")
    assert not tiles["s+e"].has_css_class("matched")
    assert page.try_it_buffer.get_char_count() == 0
    page._preview_key(None, ord("h"), 0, Gdk.ModifierType.CONTROL_MASK)
    assert "s+e+e" in tiles
    page.try_it_buffer.set_text("ሰላም")
    assert page.clear_button.get_sensitive()
    assert not page.placeholder.get_visible()
    page.clear_button.emit("clicked")
    assert page.placeholder.get_visible()
    assert "h" in page.quick_guide_card.tiles
    page.cleanup()


def test_layout_preview_tracks_selected_consonant(config):
    page = LayoutPage(config_manager=config)
    page._families["s"].emit("clicked")
    assert not page._families["h"].has_css_class("key-selected")
    assert page._families["s"].has_css_class("key-selected")
    assert page.guide.tiles["s+e"].get_first_child().get_label() == "ሰ"


def test_editor_stays_narrow_after_layout_reload(config):
    from gi.repository import Gtk
    from geezkey.app.assignments_page import AssignmentsPage

    page = AssignmentsPage(config_manager=config)
    page.set_narrow_mode(True)
    page.reload_layout()
    assert page.header_box.get_orientation() == Gtk.Orientation.VERTICAL


def test_sidebar_respects_unsaved_edits(config, monkeypatch):
    from geezkey.app import window

    monkeypatch.setattr(window, "ConfigManager", lambda: config)
    win = window.GeezKeyWindow(application=None)
    try:
        win.nav_buttons["assignments"].emit("clicked")
        editor = win.assignments_page
        editor.v2_session.clear("base", "KEY_B")
        prompts = []
        monkeypatch.setattr(
            editor, "prompt_unsaved_changes",
            lambda parent_window, on_discard: prompts.append(on_discard),
        )
        win.nav_buttons["home"].emit("clicked")
        assert win.stack.get_visible_child() == editor
        assert win.nav_buttons["assignments"].has_css_class("current")
        assert len(prompts) == 1
        editor.discard_changes()
        prompts[0]()
        assert win.stack.get_visible_child() == win.home_page
        assert win.nav_buttons["home"].has_css_class("current")
    finally:
        win.home_page.cleanup()
        win.destroy()
