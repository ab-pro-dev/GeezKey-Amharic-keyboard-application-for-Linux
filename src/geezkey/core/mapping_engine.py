"""Mapping engine for translating keyboard events into layout-mapped characters."""

from typing import Any

from geezkey.core.validation import ALLOWED_KEYS


class MappingEngine:
    """Translates keyboard events into layout-mapped characters."""

    def __init__(self, layout: dict[str, Any] | Any) -> None:
        self._base: dict[str, str] = {}
        self._shift: dict[str, str] = {}

        if isinstance(layout, dict):
            layers = layout.get("layers")
            if isinstance(layers, dict):
                base_raw = layers.get("base")
                if isinstance(base_raw, dict):
                    self._base = {
                        k: v
                        for k, v in base_raw.items()
                        if k in ALLOWED_KEYS and isinstance(v, str)
                    }

                shift_raw = layers.get("shift")
                if isinstance(shift_raw, dict):
                    self._shift = {
                        k: v
                        for k, v in shift_raw.items()
                        if k in ALLOWED_KEYS and isinstance(v, str)
                    }

    def resolve(
        self,
        key: str | Any,
        shift: bool | Any = False,
        ctrl: bool | Any = False,
        alt: bool | Any = False,
        meta: bool | Any = False,
    ) -> str | None:
        """Resolve a key event with modifier state to a mapped character or None.

        Returns the mapped character string to commit, or None meaning pass through.
        """
        if ctrl or alt or meta:
            return None

        if not isinstance(key, str) or key not in ALLOWED_KEYS:
            return None

        target_layer = self._shift if shift else self._base
        return target_layer.get(key)
