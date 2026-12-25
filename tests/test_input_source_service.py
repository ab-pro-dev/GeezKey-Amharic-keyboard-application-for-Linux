"""Unit tests for input source service pure parser."""

import pytest

from geezkey.services.input_source_service import (
    detect_desktop_family,
    format_cross_desktop_mode_label,
    format_mode_label,
    parse_ibus_engine_name,
    parse_current_mode,
    read_current_mode_cross_desktop,
)


def test_parse_current_mode_amharic():
    assert parse_current_mode([("ibus", "geezkey"), ("xkb", "us")]) == "amharic"


def test_parse_current_mode_english():
    assert parse_current_mode([("xkb", "us"), ("ibus", "geezkey")]) == "english"
    assert parse_current_mode([("xkb", "us")]) == "english"
    assert parse_current_mode([("xkb", "fr")]) == "other"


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


def test_detect_desktop_family():
    assert detect_desktop_family({"XDG_CURRENT_DESKTOP": "GNOME"}) == "gnome"
    assert detect_desktop_family({"XDG_CURRENT_DESKTOP": "KDE"}) == "kde"
    assert detect_desktop_family({"XDG_CURRENT_DESKTOP": "XFCE"}) == "xfce"
    assert detect_desktop_family({}) == "other"


def test_parse_ibus_engine_name():
    assert parse_ibus_engine_name(None) == "unknown"
    assert parse_ibus_engine_name("xkb:fr::fra") == "other"
    assert parse_ibus_engine_name("geezkey") == "amharic"
    assert parse_ibus_engine_name("xkb:us::eng") == "english"
    assert parse_ibus_engine_name("m17n:am:sera") == "other"
    assert parse_ibus_engine_name("") == "unknown"


def test_cross_desktop_mode_uses_ibus_without_gnome_settings():
    assert read_current_mode_cross_desktop(
        env={"XDG_CURRENT_DESKTOP": "XFCE"},
        ibus_engine_output="geezkey",
    ) == "amharic"
    assert format_cross_desktop_mode_label("unknown") == "Unavailable (use the desktop input switcher)"


@pytest.mark.parametrize("desktop", ["KDE", "XFCE", "X-Cinnamon", "unknown"])
def test_non_gnome_ignores_stale_settings(desktop):
    from unittest.mock import Mock
    settings = Mock()
    settings.get_value.return_value.unpack.return_value = [("xkb", "us")]
    assert read_current_mode_cross_desktop(
        settings, env={"XDG_CURRENT_DESKTOP": desktop}, ibus_engine_output="geezkey"
    ) == "amharic"
    settings.get_value.assert_not_called()
