"""Input-source status adapters for GNOME and generic IBus desktops."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
from typing import Any, Callable, Mapping, Sequence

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


def detect_desktop_family(env: dict[str, str] | None = None) -> str:
    """Return a coarse desktop family without requiring desktop-specific APIs."""
    values = env if env is not None else os.environ
    desktop = (values.get("XDG_CURRENT_DESKTOP") or values.get("DESKTOP_SESSION") or "").lower()
    if "kde" in desktop or "plasma" in desktop:
        return "kde"
    if "xfce" in desktop:
        return "xfce"
    if "cinnamon" in desktop:
        return "cinnamon"
    if "gnome" in desktop or desktop == "ubuntu" or "unity" in desktop:
        return "gnome"
    return "other"


def parse_current_mode(mru_sources: Any) -> str:
    """Parse the current input mode from GNOME mru-sources list.

    Returns one of: "amharic", "english", "other", "unknown".
    The input is expected to be a sequence of (type, id) pairs.
    The first entry indicates the current source:
    - ("ibus", "geezkey") -> "amharic"
    - Common English XKB layouts -> "english"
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
        if source_type == "xkb" and source_id.split("+")[0] in {"us", "gb", "au", "nz"}:
            return MODE_ENGLISH
        return MODE_OTHER
    except Exception:
        return MODE_UNKNOWN


def format_mode_label(mode: str) -> str:
    """Format mode string into a user-readable label."""
    return MODE_LABELS.get(mode, MODE_LABELS[MODE_UNKNOWN])


def parse_ibus_engine_name(engine_output: Any) -> str:
    """Map the output of ``ibus engine`` to a GeezKey input mode."""
    if not isinstance(engine_output, str):
        return MODE_UNKNOWN
    engine = engine_output.strip().lower()
    if not engine:
        return MODE_UNKNOWN
    if engine == "geezkey":
        return MODE_AMHARIC
    if (engine.startswith("xkb:") and engine.endswith(":eng")) or engine in {"us", "eng"}:
        return MODE_ENGLISH
    return MODE_OTHER


def read_ibus_engine_name() -> str | None:
    """Read the current IBus engine name, returning None when unavailable."""
    try:
        result = subprocess.run(
            ["ibus", "engine"],
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return None


# --- Gio.Settings Reader Functions (separated from pure parser) ---


def get_input_sources_settings() -> Any | None:
    """Safely obtain the Gio.Settings object for org.gnome.desktop.input-sources.

    Checks schema availability first to prevent crashes on non-GNOME desktops
    or environments without the desktop schemas installed.
    Returns None if schema is missing or Gio is unavailable. Never raises.
    """
    if detect_desktop_family() != "gnome":
        return None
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


def read_current_mode_cross_desktop(
    settings: Any | None = None,
    *,
    env: dict[str, str] | None = None,
    ibus_engine_output: str | None = None,
) -> str:
    """Read input mode using GNOME settings or the generic IBus engine API.

    GNOME's MRU input-source setting remains the most detailed adapter. Other
    desktops use ``ibus engine`` and therefore report the active IBus engine
    without depending on GNOME schemas.
    """
    if detect_desktop_family(env) == "gnome":
        mode = read_current_mode(settings=settings)
        if mode != MODE_UNKNOWN:
            return mode

    engine = ibus_engine_output if ibus_engine_output is not None else read_ibus_engine_name()
    return parse_ibus_engine_name(engine)


def format_cross_desktop_mode_label(mode: str) -> str:
    """Format a mode with wording suitable when desktop integration is generic."""
    if mode == MODE_UNKNOWN:
        return "Unavailable (use the desktop input switcher)"
    return format_mode_label(mode)


def get_current_mode_label_cross_desktop(
    settings: Any | None = None,
    *,
    env: dict[str, str] | None = None,
    ibus_engine_output: str | None = None,
) -> str:
    mode = read_current_mode_cross_desktop(
        settings=settings,
        env=env,
        ibus_engine_output=ibus_engine_output,
    )
    return format_cross_desktop_mode_label(mode)


def watch_ibus_mode(update: Callable[[str], None]) -> Callable[[], None] | None:
    """Listen for IBus engine changes while the status page is visible."""
    try:
        import gi

        gi.require_version("IBus", "1.0")
        from gi.repository import IBus

        IBus.init()
        bus = IBus.Bus.new()
        if not bus.is_connected():
            return None
        bus.set_watch_ibus_signal(True)
        handler = bus.connect("global-engine-changed", lambda _, name: update(name))
        return lambda: bus.disconnect(handler)
    except (ImportError, ValueError, AttributeError, RuntimeError):
        return None


def get_component_search_dirs(
    search_dirs: Sequence[Path | str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
) -> list[Path]:
    """Use explicit directories, IBus overrides, or conventional XDG locations."""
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

    values = os.environ if env is None else env
    override = values.get("IBUS_COMPONENT_PATH")
    if override:
        return [Path(p) for p in override.split(os.pathsep) if Path(p).is_absolute()]

    user = Path(values.get("XDG_DATA_HOME", ""))
    if not user.is_absolute():
        user = Path(values.get("HOME") or Path.home()) / ".local/share"
    system = values.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share"
    roots = [user, *(Path(p) for p in system.split(os.pathsep))]
    return [root / "ibus/component" for root in roots if root.is_absolute()]


def find_component_xml(
    search_dirs: Sequence[Path | str] | None = None,
    filename: str = "geezkey.xml",
    *,
    env: Mapping[str, str] | None = None,
) -> Path | None:
    """Locate the XML on disk independently of the running daemon's registry."""
    for comp_dir in get_component_search_dirs(search_dirs, env=env):
        candidate = comp_dir / filename
        try:
            if candidate.is_file():
                return candidate
        except OSError:
            continue
    return None


def lists_geezkey(output: str) -> bool:
    """Match the engine ID, ignoring similarly named development engines."""
    return any(line.split(maxsplit=1)[:1] == ["geezkey"] for line in output.splitlines())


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

