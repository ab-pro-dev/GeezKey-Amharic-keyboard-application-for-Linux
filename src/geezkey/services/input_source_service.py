"""Service for inspecting and tracking GNOME desktop input sources."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Sequence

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


def get_component_search_dirs(
    search_dirs: Sequence[Path | str] | None = None,
) -> list[Path]:
    """Return IBus component search directories in priority order: user dir then system dirs."""
    if search_dirs is not None:
        dirs: list[Path] = []
        for d in search_dirs:
            p = Path(d)
            if p.name == "component" and p.parent.name == "ibus":
                dirs.append(p)
            elif (p / "ibus" / "component").is_dir() or not (p / "geezkey.xml").is_file():
                dirs.append(p / "ibus" / "component")
            else:
                dirs.append(p)
        return dirs

    user_dir = Path.home() / ".local" / "share" / "ibus" / "component"
    xdg_env = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share")
    system_dirs = [
        Path(p.strip()) / "ibus" / "component"
        for p in xdg_env.split(":")
        if p.strip()
    ]
    return [user_dir] + system_dirs


def find_component_xml(
    search_dirs: Sequence[Path | str] | None = None,
    filename: str = "geezkey.xml",
) -> Path | None:
    """Search for IBus component XML file in user directory then XDG_DATA_DIRS.

    Searches ~/.local/share/ibus/component/ first, then every directory in
    XDG_DATA_DIRS under ibus/component/<filename>.
    Returns the first matching Path found, or None. Never raises.
    """
    try:
        for comp_dir in get_component_search_dirs(search_dirs):
            candidate = comp_dir / filename
            if candidate.is_file():
                return candidate
            sub_candidate = comp_dir / "ibus" / "component" / filename
            if sub_candidate.is_file():
                return sub_candidate
        return None
    except Exception:
        return None


def format_component_status(
    found_path: Path | None,
    search_dirs: Sequence[Path | str] | None = None,
) -> str:
    """Format IBus component installation status text."""
    if found_path is not None:
        return f"Installed ({found_path})"
    dirs = get_component_search_dirs(search_dirs)
    searched_str = ", ".join(str(d) for d in dirs)
    return f"Not installed (searched: {searched_str})"

