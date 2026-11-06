"""Service for inspecting and tracking GNOME desktop input sources."""

from __future__ import annotations

from typing import Any

GNOME_INPUT_SOURCES_SCHEMA = "org.gnome.desktop.input-sources"
MRU_SOURCES_KEY = "mru-sources"

MODE_AMHARIC = "amharic"
MODE_ENGLISH = "english"
MODE_OTHER = "other"
MODE_UNKNOWN = "unknown"

MODE_LABELS = {
    MODE_AMHARIC: "Amharic (GeezKey)",
    MODE_ENGLISH: "English",
    MODE_OTHER: "Other input source",
    MODE_UNKNOWN: "Unknown (could not read desktop input sources)",
}


def parse_current_mode(mru_sources: Any) -> str:
    """Parse the current input mode from GNOME mru-sources list.

    Returns one of: "amharic", "english", "other", "unknown".
    The input is expected to be a sequence of (type, id) pairs.
    The first entry indicates the current source:
    - ("ibus", "geezkey") -> "amharic"
    - ("xkb", ...) -> "english"
    - Any other entry -> "other"
    - Empty or malformed input -> "unknown"

    Never raises.
    """
    try:
        if not isinstance(mru_sources, (list, tuple)) or not mru_sources:
            return MODE_UNKNOWN

        first = mru_sources[0]
        if not isinstance(first, (list, tuple)) or len(first) != 2:
            return MODE_UNKNOWN

        source_type, source_id = first
        if not isinstance(source_type, str) or not isinstance(source_id, str):
            return MODE_UNKNOWN

        if source_type == "ibus" and source_id == "geezkey":
            return MODE_AMHARIC
        if source_type == "xkb":
            return MODE_ENGLISH
        return MODE_OTHER
    except Exception:
        return MODE_UNKNOWN


def format_mode_label(mode: str) -> str:
    """Format mode string into a user-readable label."""
    return MODE_LABELS.get(mode, MODE_LABELS[MODE_UNKNOWN])


# --- Gio.Settings Reader Functions (separated from pure parser) ---


def get_input_sources_settings() -> Any | None:
    """Safely obtain the Gio.Settings object for org.gnome.desktop.input-sources.

    Checks schema availability first to prevent crashes on non-GNOME desktops
    or environments without the desktop schemas installed.
    Returns None if schema is missing or Gio is unavailable. Never raises.
    """
    try:
        from gi.repository import Gio

        schema_source = Gio.SettingsSchemaSource.get_default()
        if schema_source is None:
            return None
        schema = schema_source.lookup(GNOME_INPUT_SOURCES_SCHEMA, True)
        if schema is None:
            return None
        return Gio.Settings.new(GNOME_INPUT_SOURCES_SCHEMA)
    except Exception:
        return None


def read_current_mode(settings: Any | None = None) -> str:
    """Read the current input mode from desktop settings via Gio.Settings.

    Gets the mru-sources value through Gio.Settings.
    Returns "unknown" if schema is missing, settings cannot be read,
    or input sources are unparseable. Never raises.
    """
    try:
        if settings is None:
            settings = get_input_sources_settings()
        if settings is None:
            return MODE_UNKNOWN

        val = settings.get_value(MRU_SOURCES_KEY)
        if val is None:
            return MODE_UNKNOWN
        unpacked = val.unpack()
        return parse_current_mode(unpacked)
    except Exception:
        return MODE_UNKNOWN


get_current_mode = read_current_mode


def get_current_mode_label(settings: Any | None = None) -> str:
    """Read and format current input mode into a human-readable string.

    Returns one of:
    - "Amharic (GeezKey)"
    - "English"
    - "Other input source"
    - "Unknown (could not read desktop input sources)"
    """
    mode = read_current_mode(settings=settings)
    return format_mode_label(mode)
