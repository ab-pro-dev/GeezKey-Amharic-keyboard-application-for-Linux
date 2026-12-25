import json
from pathlib import Path
import pytest

from geezkey.app.home_page import (
    check_ibus_component_installed,
    check_ibus_engine_registered,
    find_component_xml,
    format_component_status,
    format_quick_guide_text,
    get_active_layout_key,
    get_home_page_data,
    get_quick_guide_data,
)
from geezkey.core.config_manager import ConfigManager

SAMPLE_VALID_LAYOUT = {
    "schema_version": 2,
    "name": "Custom Amharic Layout",
    "description": "Amharic vowel layout",
    "vowels": {"KEY_A": 3, "KEY_U": 1, "KEY_I": 2, "KEY_E": 4, "KEY_O": 7},
    "double_press": {},
    "standalone_vowels": ["አ", "ኡ", "ኢ", "ኣ", "ኤ", "እ", "ኦ"],
    "layers": {
        "base": {
            "KEY_A": "ሀ",
            "KEY_B": ["በ", "ቡ", "ቢ", "ባ", "ቤ", "ብ", "ቦ"],
        },
        "shift": {
            "KEY_A": "ሃ",
            "KEY_E": "እ",
        },
    },
}


def test_check_ibus_engine_registered_found():
    sample_output = "  geezkey - GeezKey (Amharic)\n  geezkeyspike - Spike\n"
    assert check_ibus_engine_registered(sample_output) is True


def test_check_ibus_engine_registered_not_found():
    sample_output = "  us - English (US)\n  other - Other Engine\n"
    assert check_ibus_engine_registered(sample_output) is False
    assert check_ibus_engine_registered("") is False


def test_check_ibus_component_installed(tmp_path: Path):
    component_file = tmp_path / "geezkey.xml"
    assert check_ibus_component_installed(component_file) is False

    component_file.write_text("<component></component>", encoding="utf-8")
    assert check_ibus_component_installed(component_file) is True


def test_find_component_xml_found_in_user_dir(tmp_path: Path):
    user_dir = tmp_path / "user_share"
    sys_dir = tmp_path / "sys_share"
    user_comp = user_dir / "ibus" / "component"
    user_comp.mkdir(parents=True)
    xml_path = user_comp / "geezkey.xml"
    xml_path.write_text("<xml/>", encoding="utf-8")

    res = find_component_xml(search_dirs=[user_dir, sys_dir])
    assert res == xml_path


def test_find_component_xml_found_in_system_dir(tmp_path: Path):
    user_dir = tmp_path / "user_share"
    sys_dir = tmp_path / "sys_share"
    sys_comp = sys_dir / "ibus" / "component"
    sys_comp.mkdir(parents=True)
    xml_path = sys_comp / "geezkey.xml"
    xml_path.write_text("<xml/>", encoding="utf-8")

    res = find_component_xml(search_dirs=[user_dir, sys_dir])
    assert res == xml_path


def test_find_component_xml_user_dir_wins(tmp_path: Path):
    user_dir = tmp_path / "user_share"
    sys_dir = tmp_path / "sys_share"

    user_comp = user_dir / "ibus" / "component"
    user_comp.mkdir(parents=True)
    user_xml = user_comp / "geezkey.xml"
    user_xml.write_text("<user_xml/>", encoding="utf-8")

    sys_comp = sys_dir / "ibus" / "component"
    sys_comp.mkdir(parents=True)
    sys_xml = sys_comp / "geezkey.xml"
    sys_xml.write_text("<sys_xml/>", encoding="utf-8")

    res = find_component_xml(search_dirs=[user_dir, sys_dir])
    assert res == user_xml


def test_find_component_xml_not_found(tmp_path: Path):
    user_dir = tmp_path / "user_share"
    sys_dir = tmp_path / "sys_share"
    res = find_component_xml(search_dirs=[user_dir, sys_dir])
    assert res is None


def test_format_component_status_installed_and_not_installed(tmp_path: Path):
    sample_xml = tmp_path / "geezkey.xml"
    assert format_component_status(sample_xml) == f"Installed ({sample_xml})"

    not_inst = format_component_status(None, search_dirs=[tmp_path])
    assert "Not installed (searched:" in not_inst
    assert str(tmp_path) in not_inst


def test_get_active_layout_key_default(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    assert get_active_layout_key(cm) == "default"


def test_get_active_layout_key_from_config(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    cm.config_file.write_text('{"current_layout": "custom"}', encoding="utf-8")
    assert get_active_layout_key(cm) == "custom"


def test_get_active_layout_key_corrupted_config(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    cm.config_file.write_text("INVALID JSON", encoding="utf-8")
    assert get_active_layout_key(cm) == "default"


def test_get_home_page_data_default(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    fake_component = tmp_path / "geezkey.xml"
    data = get_home_page_data(
        cm,
        component_path=fake_component,
        ibus_output="other - Other Engine",
    )

    assert data["input_mode"] == "(not yet implemented)"
    assert data["active_layout_key"] == "default"
    assert "Default" in data["active_layout_name"]
    assert data["available_layouts"] == ["default"]
    assert data["component_installed"] is False
    assert data["engine_registered"] is False
    assert data["wait_time_ms"] == 1500


def test_get_home_page_data_custom_layout(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    save_res = cm.save_layout("custom", SAMPLE_VALID_LAYOUT)
    assert save_res.ok is True

    cm.config_file.write_text('{"current_layout": "custom"}', encoding="utf-8")

    fake_component = tmp_path / "geezkey.xml"
    fake_component.write_text("<xml/>", encoding="utf-8")

    data = get_home_page_data(
        cm,
        component_path=fake_component,
        ibus_output="geezkey - GeezKey (Amharic)",
    )

    assert data["active_layout_key"] == "custom"
    assert data["active_layout_name"] == "Custom Amharic Layout"
    assert data["available_layouts"] == ["custom", "default"]
    assert data["component_installed"] is True
    assert data["engine_registered"] is True
    assert data["wait_time_ms"] == 1500


def test_get_home_page_data_custom_wait_time(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    cm.config_file.write_text('{"preferences": {"compose_timeout_ms": 2200}}', encoding="utf-8")
    data = get_home_page_data(cm)
    assert data["wait_time_ms"] == 2200


@pytest.mark.gtk
def test_home_page_live_update_and_cleanup(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    from unittest.mock import MagicMock
    from geezkey.app.home_page import HomePage

    class FakeSettings:
        def __init__(self, initial_val):
            self._val = initial_val
            self._callbacks = []
            self.disconnected = False

        def connect(self, signal, callback):
            self._callbacks.append(callback)
            return len(self._callbacks)

        def disconnect(self, handler_id):
            self.disconnected = True

        def get_value(self, key):
            return MagicMock(unpack=lambda: self._val)

        def trigger_change(self, new_val):
            self._val = new_val
            for cb in self._callbacks:
                cb(self, "mru-sources")

    cm = ConfigManager(tmp_path)
    fake_settings = FakeSettings([("xkb", "us"), ("ibus", "geezkey")])
    page = HomePage(config_manager=cm, settings=fake_settings)

    # Initial check
    assert getattr(page, "mode_row", getattr(page, "mode_label", None)) is not None
    if hasattr(page, "mode_row"):
        assert page.mode_row.get_subtitle() == "English"
    else:
        assert "English" in page.mode_label.get_text()

    # Trigger live update to Amharic
    fake_settings.trigger_change([("ibus", "geezkey"), ("xkb", "us")])
    if hasattr(page, "mode_row"):
        assert page.mode_row.get_subtitle() == "Amharic (GeezKey)"
    else:
        assert "Amharic (GeezKey)" in page.mode_label.get_text()

    # Cleanup
    page.cleanup()

    assert fake_settings.disconnected is True


def test_ibus_tracker_updates_and_disconnects(monkeypatch):
    from unittest.mock import Mock
    from geezkey.app import home_page

    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "XFCE")
    monkeypatch.setattr("geezkey.services.input_source_service.read_ibus_engine_name",
                        lambda: "xkb:us::eng")
    watch = Mock()
    monkeypatch.setattr(home_page, "watch_ibus_mode", watch)
    handlers = {}
    page = Mock()
    page.connect.side_effect = lambda name, fn: handlers.setdefault(name, fn)
    cleanup = home_page._track_ibus_mode(page)
    handlers["map"](page)
    page.card_mode_val.set_text.assert_called_with("English")
    watch.call_args.args[0]("geezkey")
    page.card_mode_val.set_text.assert_called_with("Amharic (GeezKey)")
    handlers["unmap"](page)
    cleanup()
    watch.return_value.assert_called_once_with()
    assert page.disconnect.call_count == 2


def test_validate_dialog_layout_name():
    from geezkey.app.home_page import validate_dialog_layout_name

    ok, val = validate_dialog_layout_name("my_layout")
    assert ok is True
    assert val == "my_layout"

    ok, val = validate_dialog_layout_name("custom.json")
    assert ok is True
    assert val == "custom"

    ok, _ = validate_dialog_layout_name("")
    assert ok is False

    ok, _ = validate_dialog_layout_name("   ")
    assert ok is False

    ok, _ = validate_dialog_layout_name("../sneaky")
    assert ok is False

    ok, _ = validate_dialog_layout_name("sub/dir")
    assert ok is False

    ok, _ = validate_dialog_layout_name("sub\\dir")
    assert ok is False

    ok, _ = validate_dialog_layout_name("a" * 65)
    assert ok is False

    ok, _ = validate_dialog_layout_name(None)
    assert ok is False


def test_build_layout_row_models():
    from geezkey.app.home_page import build_layout_row_models

    models = build_layout_row_models(["default", "custom", "amharic"], "custom")
    assert len(models) == 3
    assert models[0] == {"name": "default", "is_active": False}
    assert models[1] == {"name": "custom", "is_active": True}
    assert models[2] == {"name": "amharic", "is_active": False}

    assert build_layout_row_models([], "default") == []


def test_format_import_result_message():
    from geezkey.app.home_page import format_import_result_message

    msg_ok = format_import_result_message(True, "custom")
    assert "Successfully imported layout 'custom'" in msg_ok

    msg_warn = format_import_result_message(
        True, "custom", warnings=["duplicate character 'ሀ'"]
    )
    assert "Imported 'custom' with warnings: duplicate character 'ሀ'" in msg_warn

    msg_fail = format_import_result_message(
        False, "custom", error_message="Invalid layout file"
    )
    assert "Invalid layout file" in msg_fail


@pytest.mark.gtk
def test_home_page_layout_management_actions_and_callback(tmp_path: Path):
    from geezkey.app.home_page import HomePage

    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    cm.save_layout("custom", SAMPLE_VALID_LAYOUT)

    changed_events: list[str] = []
    page = HomePage(
        config_manager=cm,
        on_layout_changed=lambda name: changed_events.append(name),
    )

    # 1. Set active layout
    page._on_set_active_clicked("custom")
    assert changed_events == ["custom"]
    assert cm.config_file.is_file()
    with open(cm.config_file, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    assert cfg.get("current_layout") == "custom"

    # 2. Create layout
    page._perform_create_layout("cloned_layout")
    assert (cm.layouts_dir / "cloned_layout.json").is_file()

    # 3. Create layout with invalid name fails gracefully
    page._perform_create_layout("../sneaky")
    # No crash, status updated
    status_text = (
        page.status_row.get_title()
        if hasattr(page, "status_row")
        else page.status_label.get_text()
    )
    assert "cannot contain slashes" in status_text.lower() or "invalid" in status_text.lower()

    # 4. Restore default layout
    page._perform_restore_default()
    assert (cm.layouts_dir / "default.json.bak").is_file()

    page.cleanup()


def test_quick_guide_data_from_layout():
    """Verify quick-guide data is extracted correctly from layout and handles missing KEY_H."""
    # 1. Custom layout with KEY_H and standard combinations
    layout = {
        "schema_version": 2,
        "vowels": {"KEY_A": 1, "KEY_U": 2, "KEY_I": 3, "KEY_E": 5, "KEY_O": 7},
        "double_press": {"KEY_A": 4},
        "layers": {
            "base": {
                "KEY_H": ["ሀ", "ሁ", "ሂ", "ሃ", "ሄ", "ህ", "ሆ"],
            }
        },
    }
    items = get_quick_guide_data(layout)
    assert items == [
        ("h+a", "ሀ"),
        ("h+u", "ሁ"),
        ("h+i", "ሂ"),
        ("h+a+a", "ሃ"),
        ("h+e", "ሄ"),
        ("h", "ህ"),
        ("h+o", "ሆ"),
    ]
    formatted = format_quick_guide_text(items)
    assert formatted == "h+a = ሀ, h+u = ሁ, h+i = ሂ, h+a+a = ሃ, h+e = ሄ, h = ህ, h+o = ሆ"

    # 2. Missing KEY_H in base layer
    missing_h_layout = {
        "schema_version": 2,
        "vowels": {"KEY_A": 1, "KEY_U": 2},
        "layers": {"base": {"KEY_B": ["በ", "ቡ", "ቢ", "ባ", "ቤ", "ብ", "ቦ"]}},
    }
    assert get_quick_guide_data(missing_h_layout) is None
    assert format_quick_guide_text(None) == ""

    # 3. KEY_H with fewer than 7 forms or single string
    short_h_layout = {
        "schema_version": 2,
        "layers": {"base": {"KEY_H": ["ሀ", "ሁ"]}},
    }
    assert get_quick_guide_data(short_h_layout) is None

    direct_h_layout = {
        "schema_version": 2,
        "layers": {"base": {"KEY_H": "ሀ"}},
    }
    assert get_quick_guide_data(direct_h_layout) is None


@pytest.mark.gtk
def test_quick_guide_card_visibility_on_home_page(tmp_path: Path):
    """Verify quick-guide card shows for layouts with KEY_H and hides when KEY_H is missing."""
    from geezkey.app.home_page import HomePage

    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    # Default layout has KEY_H -> card visible
    page = HomePage(config_manager=cm)
    if hasattr(page, "quick_guide_group"):
        assert page.quick_guide_group.get_visible() is True
    if hasattr(page, "quick_guide_card"):
        assert page.quick_guide_card.get_visible() is True

    # Save and switch to layout without KEY_H -> card hides
    cm.save_layout("no_h", SAMPLE_VALID_LAYOUT)  # SAMPLE_VALID_LAYOUT has no KEY_H
    page._on_set_active_clicked("no_h")

    if hasattr(page, "quick_guide_group"):
        assert page.quick_guide_group.get_visible() is False
    if hasattr(page, "quick_guide_card"):
        assert page.quick_guide_card.get_visible() is False

    # Switch back to default -> card shows again
    page._on_set_active_clicked("default")
    if hasattr(page, "quick_guide_group"):
        assert page.quick_guide_group.get_visible() is True
    if hasattr(page, "quick_guide_card"):
        assert page.quick_guide_card.get_visible() is True

    page.cleanup()


@pytest.mark.gtk
def test_try_it_security_no_write_or_log(tmp_path: Path):
    """Verify Try It box code and clear action never write, log, or persist user input."""
    import inspect
    from geezkey.app.home_page import HomePage

    # Static inspection of the try-it methods in HomePage
    source_lines = inspect.getsourcelines(HomePage._on_try_it_clear_clicked)[0]
    # Filter out comments and docstrings
    code_lines = [
        line.strip()
        for line in source_lines
        if line.strip() and not line.strip().startswith(("#", '"""', "'''", "*"))
    ]
    code_body = "\n".join(code_lines)
    forbidden_tokens = ["write", "open(", "print(", "logger.", "logging.", "post", "send", "save"]
    for token in forbidden_tokens:
        assert token not in code_body, f"Forbidden token {token!r} found in _on_try_it_clear_clicked source"

    # Runtime behavior test
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    page = HomePage(config_manager=cm)

    assert hasattr(page, "try_it_buffer")
    assert hasattr(page, "try_it_view")
    assert "ethiopic" in page.try_it_view.get_css_classes()

    # Enter text into the buffer
    page.try_it_buffer.set_text("ሰላም ዓለም!")
    start = page.try_it_buffer.get_start_iter()
    end = page.try_it_buffer.get_end_iter()
    assert page.try_it_buffer.get_text(start, end, False) == "ሰላም ዓለም!"

    # Clear buffer
    page._on_try_it_clear_clicked(None)
    start = page.try_it_buffer.get_start_iter()
    end = page.try_it_buffer.get_end_iter()
    assert page.try_it_buffer.get_text(start, end, False) == ""

    page.cleanup()


@pytest.mark.gtk
def test_delete_button_sensitivity_and_tooltips(tmp_path: Path):
    """Verify Delete button sensitivity and tooltips for active, built-in and custom layouts."""
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk
    from geezkey.app.home_page import HomePage
    from geezkey.core.layout_manager import install_bundled_v2_layout

    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    # Add custom layout
    cm.save_layout("custom1", SAMPLE_VALID_LAYOUT)
    # Ensure vowel layout exists
    install_bundled_v2_layout(cm, "vowel")

    page = HomePage(config_manager=cm)

    def find_buttons(widget: Gtk.Widget) -> list[Gtk.Button]:
        btns = []
        if isinstance(widget, Gtk.Button):
            btns.append(widget)
        c = widget.get_first_child()
        while c:
            btns.extend(find_buttons(c))
            c = c.get_next_sibling()
        return btns

    for row in page._layout_rows:
        title = row.get_title() if hasattr(row, "get_title") else ""
        btns = find_buttons(row)
        trash_btn = next((b for b in btns if b.get_icon_name() == "user-trash-symbolic"), None)
        assert trash_btn is not None, f"Trash button missing in row for {title}"

        if title == "default":
            assert trash_btn.get_sensitive() is False
            assert trash_btn.get_tooltip_text() == "The active layout cannot be deleted. Switch to another layout first."
        elif title == "vowel":
            assert trash_btn.get_sensitive() is False
            assert trash_btn.get_tooltip_text() == "Built-in layouts cannot be deleted. Use Restore Default instead."
        elif title == "custom1":
            assert trash_btn.get_sensitive() is True
            assert trash_btn.get_tooltip_text() == "Delete layout"

    page.cleanup()




