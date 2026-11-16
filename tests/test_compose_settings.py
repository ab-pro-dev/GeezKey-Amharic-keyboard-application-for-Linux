"""Unit tests for compose settings and timeout clamping."""

import json
import math
from pathlib import Path
import pytest

from geezkey.core.compose_settings import (
    DEFAULT_COMPOSE_TIMEOUT_MS,
    MAX_COMPOSE_TIMEOUT_MS,
    MIN_COMPOSE_TIMEOUT_MS,
    clamp_timeout,
    read_timeout_ms,
)


def test_compose_settings_constants():
    assert DEFAULT_COMPOSE_TIMEOUT_MS == 1500
    assert MIN_COMPOSE_TIMEOUT_MS == 200
    assert MAX_COMPOSE_TIMEOUT_MS == 5000


def test_clamp_timeout_in_range():
    assert clamp_timeout(1500) == 1500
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
    # bool is a subclass of int in Python; must be ignored -> default 1500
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
