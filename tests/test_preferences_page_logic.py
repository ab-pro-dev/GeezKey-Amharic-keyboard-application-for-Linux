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
