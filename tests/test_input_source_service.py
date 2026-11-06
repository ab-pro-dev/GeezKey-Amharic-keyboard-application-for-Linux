"""Unit tests for input source service pure parser."""

import pytest

from geezkey.services.input_source_service import (
    format_mode_label,
    parse_current_mode,
)


def test_parse_current_mode_amharic():
    assert parse_current_mode([("ibus", "geezkey"), ("xkb", "us")]) == "amharic"


def test_parse_current_mode_english():
    assert parse_current_mode([("xkb", "us"), ("ibus", "geezkey")]) == "english"
    assert parse_current_mode([("xkb", "us")]) == "english"
    assert parse_current_mode([("xkb", "fr")]) == "english"


def test_parse_current_mode_other():
    assert parse_current_mode([("ibus", "other-engine")]) == "other"
    assert parse_current_mode([("ibus", "m17n:am:sera")]) == "other"
    assert parse_current_mode([("custom", "engine")]) == "other"


def test_parse_current_mode_unknown_and_malformed():
    assert parse_current_mode([]) == "unknown"
    assert parse_current_mode(None) == "unknown"
    assert parse_current_mode([("x",)]) == "unknown"
    assert parse_current_mode([1, 2]) == "unknown"
    assert parse_current_mode([("xkb", 123)]) == "unknown"
    assert parse_current_mode([(123, "us")]) == "unknown"
    assert parse_current_mode("not-a-list") == "unknown"
    assert parse_current_mode({}) == "unknown"
    assert parse_current_mode([[]]) == "unknown"


def test_format_mode_label():
    assert format_mode_label("amharic") == "Amharic (GeezKey)"
    assert format_mode_label("english") == "English"
    assert format_mode_label("other") == "Other input source"
    assert (
        format_mode_label("unknown")
        == "Unknown (could not read desktop input sources)"
    )
    assert (
        format_mode_label("anything-else")
        == "Unknown (could not read desktop input sources)"
    )
