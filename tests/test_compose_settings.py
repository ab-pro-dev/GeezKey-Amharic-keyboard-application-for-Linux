"""Unit tests for compose settings, timeout clamping, and typing mode state."""

import json
import math
from pathlib import Path
import pytest

from geezkey.app.preferences_page import load_preferences, save_preference
from geezkey.core.compose_settings import (
    DEFAULT_COMPOSE_TIMEOUT_MS,
    MAX_COMPOSE_TIMEOUT_MS,
    MIN_COMPOSE_TIMEOUT_MS,
    clamp_timeout,
    read_timeout_ms,
    typing_mode_state,
)
from geezkey.core.config_manager import ConfigManager


def test_clamp_timeout_in_range():
    assert clamp_timeout(2000) == 2000
    assert clamp_timeout(500) == 500
    assert clamp_timeout(4500) == 4500
    assert clamp_timeout(200) == 200
    assert clamp_timeout(5000) == 5000


def test_clamp_timeout_below():
    assert clamp_timeout(50) == 200
    assert clamp_timeout(0) == 200
    assert clamp_timeout(199) == 200


def test_clamp_timeout_above():
    assert clamp_timeout(5001) == 5000
    assert clamp_timeout(9000) == 5000
    assert clamp_timeout(100000) == 5000


def test_clamp_timeout_float():
    assert clamp_timeout(1500.5) == 1500
    assert clamp_timeout(50.2) == 200
    assert clamp_timeout(9999.9) == 5000


def test_clamp_timeout_bool():
    # bool is a subclass of int in Python; must be ignored -> default 2000
    assert clamp_timeout(True) == DEFAULT_COMPOSE_TIMEOUT_MS
    assert clamp_timeout(False) == DEFAULT_COMPOSE_TIMEOUT_MS


def test_clamp_timeout_string():
    assert clamp_timeout("2000") == DEFAULT_COMPOSE_TIMEOUT_MS
    assert clamp_timeout("fast") == DEFAULT_COMPOSE_TIMEOUT_MS
    assert clamp_timeout("") == DEFAULT_COMPOSE_TIMEOUT_MS


def test_clamp_timeout_none():
    assert clamp_timeout(None) == DEFAULT_COMPOSE_TIMEOUT_MS


def test_clamp_timeout_negative():
    assert clamp_timeout(-1) == DEFAULT_COMPOSE_TIMEOUT_MS
    assert clamp_timeout(-500) == DEFAULT_COMPOSE_TIMEOUT_MS
    assert clamp_timeout(-9999.5) == DEFAULT_COMPOSE_TIMEOUT_MS


def test_clamp_timeout_nan_inf():
    assert clamp_timeout(float("nan")) == DEFAULT_COMPOSE_TIMEOUT_MS
    assert clamp_timeout(float("inf")) == DEFAULT_COMPOSE_TIMEOUT_MS
    assert clamp_timeout(float("-inf")) == DEFAULT_COMPOSE_TIMEOUT_MS


def test_read_timeout_ms_missing_file(tmp_path: Path):
    missing = tmp_path / "does_not_exist.json"
    assert read_timeout_ms(missing) == DEFAULT_COMPOSE_TIMEOUT_MS


def test_read_timeout_ms_missing_key(tmp_path: Path):
    cfg = tmp_path / "config.json"
    cfg.write_text("{}", encoding="utf-8")
    assert read_timeout_ms(cfg) == DEFAULT_COMPOSE_TIMEOUT_MS

    cfg.write_text(json.dumps({"preferences": {}}), encoding="utf-8")
    assert read_timeout_ms(cfg) == DEFAULT_COMPOSE_TIMEOUT_MS


def test_read_timeout_ms_bad_json(tmp_path: Path):
    cfg = tmp_path / "config.json"
    cfg.write_text("{not valid json!", encoding="utf-8")
    assert read_timeout_ms(cfg) == DEFAULT_COMPOSE_TIMEOUT_MS


def test_read_timeout_ms_valid_and_clamped(tmp_path: Path):
    cfg = tmp_path / "config.json"
    cfg.write_text(json.dumps({"preferences": {"compose_timeout_ms": 1200}}), encoding="utf-8")
    assert read_timeout_ms(cfg) == 1200

    cfg.write_text(json.dumps({"preferences": {"compose_timeout_ms": 50}}), encoding="utf-8")
    assert read_timeout_ms(cfg) == 200

    cfg.write_text(json.dumps({"preferences": {"compose_timeout_ms": 9999}}), encoding="utf-8")
    assert read_timeout_ms(cfg) == 5000


def test_typing_mode_state_no_v2_layouts():
    layout_infos = [{"name": "default", "schema_version": 1}]
    state = typing_mode_state(layout_infos, active_name="default", previous_name=None)
    assert state.mode_label == "Direct mode (one key, one letter)"
    assert state.button_label == "Install vowel mode"
    assert state.action == "install"
    assert state.target_layout == "vowel"


def test_typing_mode_state_v2_exists_not_active():
    layout_infos = [
        {"name": "default", "schema_version": 1},
        {"name": "vowel", "schema_version": 2},
    ]
    state = typing_mode_state(layout_infos, active_name="default", previous_name="default")
    assert state.mode_label == "Direct mode (one key, one letter)"
    assert state.button_label == "Use vowel mode"
    assert state.action == "use"
    assert state.target_layout == "vowel"


def test_typing_mode_state_v2_exists_prefer_vowel():
    layout_infos = [
        {"name": "default", "schema_version": 1},
        {"name": "custom_v2", "schema_version": 2},
        {"name": "vowel", "schema_version": 2},
    ]
    state = typing_mode_state(layout_infos, active_name="default")
    assert state.target_layout == "vowel"


def test_typing_mode_state_v2_exists_other_name():
    layout_infos = [
        {"name": "default", "schema_version": 1},
        {"name": "my_vowel", "schema_version": 2},
    ]
    state = typing_mode_state(layout_infos, active_name="default")
    assert state.mode_label == "Direct mode (one key, one letter)"
    assert state.button_label == "Use vowel mode"
    assert state.action == "use"
    assert state.target_layout == "my_vowel"


def test_typing_mode_state_v2_active_with_valid_previous():
    layout_infos = [
        {"name": "default", "schema_version": 1},
        {"name": "mine", "schema_version": 1},
        {"name": "vowel", "schema_version": 2},
    ]
    state = typing_mode_state(layout_infos, active_name="vowel", previous_name="mine")
    assert state.mode_label == "Vowel mode"
    assert state.button_label == "Back to direct mode"
    assert state.action == "back"
    assert state.target_layout == "mine"


def test_typing_mode_state_v2_active_with_missing_previous():
    layout_infos = [
        {"name": "default", "schema_version": 1},
        {"name": "vowel", "schema_version": 2},
    ]
    # previous layout "deleted" no longer exists
    state = typing_mode_state(layout_infos, active_name="vowel", previous_name="deleted")
    assert state.mode_label == "Vowel mode"
    assert state.button_label == "Back to direct mode"
    assert state.action == "back"
    assert state.target_layout == "default"


def test_typing_mode_state_v2_active_with_v2_previous():
    layout_infos = [
        {"name": "default", "schema_version": 1},
        {"name": "other_v2", "schema_version": 2},
        {"name": "vowel", "schema_version": 2},
    ]
    # previous was also v2; must fall back to direct default
    state = typing_mode_state(layout_infos, active_name="vowel", previous_name="other_v2")
    assert state.target_layout == "default"


def test_previous_layout_bookkeeping(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    # Default previous_layout
    prefs = load_preferences(cm)
    assert prefs["previous_layout"] == "default"

    # Save previous_layout
    save_preference(cm, "previous_layout", "mine")
    prefs2 = load_preferences(cm)
    assert prefs2["previous_layout"] == "mine"
