from pathlib import Path

from geezkey.app.home_page import (
    check_ibus_component_installed,
    check_ibus_engine_registered,
    get_active_layout_key,
    get_home_page_data,
)
from geezkey.core.config_manager import ConfigManager

SAMPLE_VALID_LAYOUT = {
    "schema_version": 1,
    "name": "Custom Amharic Layout",
    "layers": {
        "base": {
            "KEY_A": "ሀ",
        },
        "shift": {
            "KEY_A": "ሃ",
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
