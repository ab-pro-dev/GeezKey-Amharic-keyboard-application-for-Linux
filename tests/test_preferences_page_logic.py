"""Unit tests for preferences page data handling and persistence."""

import json
from pathlib import Path

from geezkey.app.preferences_page import (
    DEFAULT_PREFERENCES,
    load_preferences,
    save_preference,
    validate_theme_choice,
)
from geezkey.core.config_manager import ConfigManager


def test_validate_theme_choice():
    assert validate_theme_choice("system") == "system"
    assert validate_theme_choice("light") == "light"
    assert validate_theme_choice("dark") == "dark"
    assert validate_theme_choice("DARK") == "dark"
    assert validate_theme_choice("Light") == "light"

    # Fallbacks
    assert validate_theme_choice("blue") == "system"
    assert validate_theme_choice("") == "system"
    assert validate_theme_choice(None) == "system"
    assert validate_theme_choice(123) == "system"


def test_load_preferences_defaults_when_missing(tmp_path: Path):
    cm = ConfigManager(tmp_path / "nonexistent")
    prefs = load_preferences(cm)
    assert prefs == DEFAULT_PREFERENCES
    assert prefs["theme"] == "system"
    assert prefs["enable_osk"] is False
    assert prefs["launch_on_login"] is False


def test_load_preferences_corrupt_file(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    cm.config_file.write_text("invalid json format {{{", encoding="utf-8")

    prefs = load_preferences(cm)
    assert prefs == DEFAULT_PREFERENCES


def test_save_and_load_preferences_roundtrip(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    # Save theme
    save_preference(cm, "theme", "dark")
    prefs = load_preferences(cm)
    assert prefs["theme"] == "dark"

    # Save enable_osk
    save_preference(cm, "enable_osk", True)
    prefs = load_preferences(cm)
    assert prefs["enable_osk"] is True

    # Save launch_on_login
    save_preference(cm, "launch_on_login", True)
    prefs = load_preferences(cm)
    assert prefs["launch_on_login"] is True

    # Verify config.json keeps original fields intact
    with open(cm.config_file, "r", encoding="utf-8") as f:
        data = json.load(f)
    assert data.get("current_layout") == "default"
    assert data["preferences"] == {
        "theme": "dark",
        "enable_osk": True,
        "launch_on_login": True,
    }


def test_save_preference_invalid_key_ignored(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    save_preference(cm, "unsupported_key", "danger")
    prefs = load_preferences(cm)
    assert "unsupported_key" not in prefs


def test_save_preference_invalid_theme_fallback(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    save_preference(cm, "theme", "invalid_theme_name")
    prefs = load_preferences(cm)
    assert prefs["theme"] == "system"


def test_theme_validation_exhaustive():
    """Verify theme validation handles System/Light/Dark, bad values, and missing values."""
    # Standard valid variations
    for val in ("system", "System", "SYSTEM", "sYsTeM"):
        assert validate_theme_choice(val) == "system"
    for val in ("light", "Light", "LIGHT", "lIgHt"):
        assert validate_theme_choice(val) == "light"
    for val in ("dark", "Dark", "DARK", "dArK"):
        assert validate_theme_choice(val) == "dark"

    # Bad values
    bad_values = ["blue", "auto", "neon", "solarized", "high-contrast", 42, -1, 3.14, True, False, [], {}, object()]
    for bad in bad_values:
        assert validate_theme_choice(bad) == "system"

    # Missing / empty values
    missing_values = [None, "", "   ", "\t", "\n"]
    for missing in missing_values:
        assert validate_theme_choice(missing) == "system"


def test_load_preferences_theme_edge_cases(tmp_path: Path):
    """Verify loading preferences with missing, old, or corrupted theme values."""
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    # Old config without 'preferences' key
    cm.config_file.write_text('{"current_layout": "default"}', encoding="utf-8")
    assert load_preferences(cm)["theme"] == "system"

    # Config with preferences dict but missing 'theme' key
    cm.config_file.write_text('{"preferences": {"enable_osk": true}}', encoding="utf-8")
    assert load_preferences(cm)["theme"] == "system"

    # Config with invalid theme value
    cm.config_file.write_text('{"preferences": {"theme": "neon"}}', encoding="utf-8")
    assert load_preferences(cm)["theme"] == "system"

    # Config with valid theme (case-insensitive)
    cm.config_file.write_text('{"preferences": {"theme": "Dark"}}', encoding="utf-8")
    assert load_preferences(cm)["theme"] == "dark"

    cm.config_file.write_text('{"preferences": {"theme": "Light"}}', encoding="utf-8")
    assert load_preferences(cm)["theme"] == "light"


def test_selected_tab_css_rule():
    """Verify that style.css sets both background-color and color together for selected tabs."""
    css_path = Path(__file__).resolve().parent.parent / "src" / "geezkey" / "app" / "style.css"
    assert css_path.is_file(), f"style.css not found at {css_path}"

    css_content = css_path.read_text(encoding="utf-8")
    assert "viewswitcher button:checked" in css_content

    # Find the rule block for selected tab
    found_rule = False
    for block in css_content.split("}"):
        if "viewswitcher button:checked" in block:
            assert "background-color" in block, "Selected tab rule must set background-color"
            assert "color" in block, "Selected tab rule must set color"
            assert "#4F46E5" in block, "Selected tab rule must use indigo #4F46E5"
            assert "#FFFFFF" in block, "Selected tab rule must use white text/icon #FFFFFF"
            found_rule = True
            break
    assert found_rule, "Could not find viewswitcher button:checked rule in style.css"


