"""Compose timeout preferences and typing mode settings.

GTK-free, IBus-free pure Python module for reading, clamping, and managing
vowel composition timeout and typing mode transitions.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Any, Sequence

DEFAULT_COMPOSE_TIMEOUT_MS: int = 2000
MIN_COMPOSE_TIMEOUT_MS: int = 200
MAX_COMPOSE_TIMEOUT_MS: int = 5000


def clamp_timeout(value: Any) -> int:
    """Validate and clamp compose timeout in milliseconds to [200, 5000].

    Only valid non-negative numbers are clamped.
    Booleans, strings, None, negative numbers, NaN, infinities, and invalid types
    are ignored and return DEFAULT_COMPOSE_TIMEOUT_MS (2000).
    """
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return DEFAULT_COMPOSE_TIMEOUT_MS

    if math.isnan(value) or math.isinf(value) or value < 0:
        return DEFAULT_COMPOSE_TIMEOUT_MS

    return int(max(MIN_COMPOSE_TIMEOUT_MS, min(MAX_COMPOSE_TIMEOUT_MS, value)))


def read_timeout_ms(config_file: Path | str) -> int:
    """Read compose_timeout_ms from preferences in config.json safely.

    Returns clamped value or DEFAULT_COMPOSE_TIMEOUT_MS on missing file,
    missing preference key, or malformed JSON.
    """
    path = Path(config_file)
    if path.is_file():
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    prefs = data.get("preferences")
                    if isinstance(prefs, dict) and "compose_timeout_ms" in prefs:
                        return clamp_timeout(prefs["compose_timeout_ms"])
        except Exception:
            pass

    return DEFAULT_COMPOSE_TIMEOUT_MS


@dataclass(frozen=True)
class TypingModeState:
    """State descriptor for home typing-mode display and actions."""

    mode_label: str
    button_label: str
    action: str
    target_layout: str


def typing_mode_state(
    layout_infos: Sequence[dict[str, Any]] | dict[str, int] | Sequence[tuple[str, int]],
    active_name: str,
    previous_name: str | None = None,
) -> TypingModeState:
    """Determine the typing mode label and offered button action.

    Pure function taking available layout descriptors, current active layout,
    and optional previous layout name.
    """
    info_map: dict[str, int] = {}
    if isinstance(layout_infos, dict):
        info_map = {
            str(k): int(v)
            for k, v in layout_infos.items()
            if isinstance(v, (int, float)) and not isinstance(v, bool)
        }
    else:
        for item in layout_infos:
            if isinstance(item, dict):
                name = item.get("name")
                ver = item.get("schema_version", 1)
                if name is not None:
                    try:
                        info_map[str(name)] = int(ver)
                    except (ValueError, TypeError):
                        info_map[str(name)] = 1
            elif isinstance(item, (tuple, list)) and len(item) >= 2:
                try:
                    info_map[str(item[0])] = int(item[1])
                except (ValueError, TypeError):
                    info_map[str(item[0])] = 1

    v2_layouts = [name for name, ver in info_map.items() if ver == 2]
    is_active_v2 = (info_map.get(active_name, 1) == 2)

    if is_active_v2:
        mode_label = "Vowel mode"
        button_label = "Back to direct mode"
        action = "back"

        # Determine target direct layout: previous if valid & direct, else default
        if (
            previous_name
            and previous_name in info_map
            and info_map[previous_name] != 2
        ):
            target_layout = previous_name
        elif "default" in info_map and info_map["default"] != 2:
            target_layout = "default"
        else:
            target_layout = "default"
    else:
        mode_label = "Direct mode (one key, one letter)"
        if not v2_layouts:
            button_label = "Install vowel mode"
            action = "install"
            target_layout = "vowel"
        else:
            button_label = "Use vowel mode"
            action = "use"
            if "vowel" in v2_layouts:
                target_layout = "vowel"
            else:
                target_layout = v2_layouts[0]

    return TypingModeState(
        mode_label=mode_label,
        button_label=button_label,
        action=action,
        target_layout=target_layout,
    )
