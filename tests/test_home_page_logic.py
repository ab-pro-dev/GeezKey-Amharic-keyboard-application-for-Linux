import json
from pathlib import Path

from geezkey.app.home_page import (
    check_ibus_component_installed,
    check_ibus_engine_registered,
    find_component_xml,
    format_component_status,
    get_active_layout_key,
    get_home_page_data,
)
from geezkey.core.config_manager import ConfigManager

SAMPLE_VALID_LAYOUT = {
    "schema_version": 2,
    "name": "Custom Amharic Layout",
    "description": "Amharic vowel layout",
    "vowels": {"KEY_A": 3, "KEY_U": 1, "KEY_I": 2, "KEY_E": 4, "KEY_O": 6},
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


def test_home_page_live_update_and_cleanup(tmp_path: Path):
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


