"""Compose timeout preferences.

GTK-free, IBus-free pure Python module for reading, clamping, and managing
vowel composition timeout.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

DEFAULT_COMPOSE_TIMEOUT_MS = 1500
MIN_COMPOSE_TIMEOUT_MS = 200
MAX_COMPOSE_TIMEOUT_MS = 5000


def clamp_timeout(value: Any) -> int:
    """Validate and clamp compose timeout in milliseconds to [200, 5000].

    Only valid non-negative numbers are clamped.
    Booleans, strings, None, negative numbers, NaN, infinities, and invalid types
    are ignored and return DEFAULT_COMPOSE_TIMEOUT_MS (1500).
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

