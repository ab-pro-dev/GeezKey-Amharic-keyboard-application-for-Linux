"""Pure, GTK-free and IBus-free compose engine for GeezKey.

Implements the vowel-combination state machine (IDLE, PENDING_CONSONANT, PENDING_VOWEL).
Supports layout format v2 with 34 Amharic families and direct entries,
and provides seamless backward compatibility for legacy v1 layouts.
Strictly enforces privacy: never logs, prints, or stores typed text.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from typing import Any

from geezkey.core.layout_v2 import convert_v1_to_v2
from geezkey.core.validation import ALLOWED_KEYS


class ComposeMode(Enum):
    """Internal state for the vowel compose engine."""

    IDLE = auto()
    PENDING_CONSONANT = auto()
    PENDING_VOWEL = auto()


@dataclass(frozen=True)
class ComposeAction:
    """Action returned by ComposeEngine after processing an event."""

    commit_text: str | None = None
    preedit_text: str | None = None
    restart_timer: bool = False
    stop_timer: bool = False
    consumed: bool = False


class ComposeEngine:
    """Pure compose engine translating keystrokes into Ethiopic vowel-combinations."""

    def __init__(self, layout: dict[str, Any] | Any) -> None:
        self.layout: dict[str, Any] = layout if isinstance(layout, dict) else {}
        self._vowels: dict[str, int] = {}
        self._double_press: dict[str, int] = {}
        self._standalone_vowels: list[str] = []

        self._base_families: dict[str, list[str]] = {}
        self._base_direct: dict[str, str] = {}
        self._shift_families: dict[str, list[str]] = {}
        self._shift_direct: dict[str, str] = {}

        self._load_layout(layout)
        self._reset_state()

    def _load_layout(self, layout: dict[str, Any] | Any) -> None:
        if not isinstance(layout, dict):
            return

        schema_ver = layout.get("schema_version")
        if schema_ver == 1:
            layout_data = convert_v1_to_v2(layout)
        elif schema_ver == 2:
            layout_data = layout
        else:
            layout_data = layout

        vowels_raw = layout_data.get("vowels")
        if isinstance(vowels_raw, dict):
            self._vowels = {
                k: int(v)
                for k, v in vowels_raw.items()
                if k in ALLOWED_KEYS and isinstance(v, int) and 1 <= v <= 7
            }

        double_raw = layout_data.get("double_press")
        if isinstance(double_raw, dict):
            self._double_press = {
                k: int(v)
                for k, v in double_raw.items()
                if k in ALLOWED_KEYS and isinstance(v, int) and 1 <= v <= 7
            }

        standalone_raw = layout_data.get("standalone_vowels")
        if isinstance(standalone_raw, list) and len(standalone_raw) == 7:
            self._standalone_vowels = [str(x) for x in standalone_raw]

        layers = layout_data.get("layers")
        if isinstance(layers, dict):
            base_raw = layers.get("base")
            if isinstance(base_raw, dict):
                for k, v in base_raw.items():
                    if k in ALLOWED_KEYS:
                        if isinstance(v, list) and len(v) in (7, 8):
                            self._base_families[k] = [str(x) for x in v]
                        elif isinstance(v, str):
                            self._base_direct[k] = v

            shift_raw = layers.get("shift")
            if isinstance(shift_raw, dict):
                for k, v in shift_raw.items():
                    if k in ALLOWED_KEYS:
                        if isinstance(v, list) and len(v) in (7, 8):
                            self._shift_families[k] = [str(x) for x in v]
                        elif isinstance(v, str):
                            self._shift_direct[k] = v

    def _reset_state(self) -> None:
        self._mode = ComposeMode.IDLE
        self._pending_char: str | None = None
        self._current_family: list[str] | None = None
        self._current_order: int | None = None
        self._last_vowel_key: str | None = None
        self._vowel_count: int = 0

    @property
    def has_pending(self) -> bool:
        """True if there is currently a pending preedit character."""
        return self._mode != ComposeMode.IDLE

    @property
    def pending_text(self) -> str | None:
        """Current preedit string, or None if idle."""
        return self._pending_char

    @property
    def mode(self) -> ComposeMode:
        """Current ComposeMode enum."""
        return self._mode

    def reset(self) -> None:
        """Reset the engine to IDLE state without returning any commit action."""
        self._reset_state()

    def commit_pending(self) -> ComposeAction:
        """Commit whatever is currently pending and transition to IDLE."""
        if self._mode != ComposeMode.IDLE and self._pending_char is not None:
            commit = self._pending_char
            self._reset_state()
            return ComposeAction(
                commit_text=commit,
                preedit_text=None,
                stop_timer=True,
                consumed=True,
            )
        return ComposeAction(consumed=False)

    def on_timeout(self) -> ComposeAction:
        """Timer expired while pending: commit current character and transition to IDLE."""
        if self._mode != ComposeMode.IDLE and self._pending_char is not None:
            commit = self._pending_char
            self._reset_state()
            return ComposeAction(
                commit_text=commit,
                preedit_text=None,
                stop_timer=True,
                consumed=True,
            )
        return ComposeAction(consumed=False)

    def on_backspace(self) -> ComposeAction:
        """Backspace pressed: if pending, cancel preedit and consume key; otherwise passthrough."""
        if self._mode != ComposeMode.IDLE:
            self._reset_state()
            return ComposeAction(
                commit_text=None,
                preedit_text=None,
                stop_timer=True,
                consumed=True,
            )
        return ComposeAction(consumed=False)

    def on_escape(self) -> ComposeAction:
        """Escape pressed: if pending, commit current character and pass Escape through."""
        if self._mode != ComposeMode.IDLE and self._pending_char is not None:
            commit = self._pending_char
            self._reset_state()
            return ComposeAction(
                commit_text=commit,
                preedit_text=None,
                stop_timer=True,
                consumed=False,
            )
        return ComposeAction(consumed=False)

    def process_key(
        self,
        key: str,
        shift: bool = False,
        ctrl: bool = False,
        alt: bool = False,
        meta: bool = False,
    ) -> ComposeAction:
        """Process a key event and return the appropriate ComposeAction."""
        # 1. Shortcuts with modifiers (Ctrl, Alt, Meta) commit pending and pass through
        if ctrl or alt or meta:
            if self._mode != ComposeMode.IDLE and self._pending_char is not None:
                commit = self._pending_char
                self._reset_state()
                return ComposeAction(
                    commit_text=commit,
                    preedit_text=None,
                    stop_timer=True,
                    consumed=False,
                )
            return ComposeAction(consumed=False)

        # 2. Key must be recognized in ALLOWED_KEYS
        if not isinstance(key, str) or key not in ALLOWED_KEYS:
            if self._mode != ComposeMode.IDLE and self._pending_char is not None:
                commit = self._pending_char
                self._reset_state()
                return ComposeAction(
                    commit_text=commit,
                    preedit_text=None,
                    stop_timer=True,
                    consumed=False,
                )
            return ComposeAction(consumed=False)

        # 3. Resolve key mapping in active layer
        families = self._shift_families if shift else self._base_families
        direct = self._shift_direct if shift else self._base_direct

        consonant_family = families.get(key)
        direct_char = direct.get(key)
        is_vowel = (not shift) and (key in self._vowels) and (consonant_family is None)

        # 4. Handle Consonant Family key press
        if consonant_family is not None:
            # 6th form (Sades) is at index 5
            new_pending = consonant_family[5]
            if self._mode == ComposeMode.IDLE:
                self._mode = ComposeMode.PENDING_CONSONANT
                self._current_family = consonant_family
                self._current_order = 6
                self._pending_char = new_pending
                self._last_vowel_key = None
                self._vowel_count = 0
                return ComposeAction(
                    commit_text=None,
                    preedit_text=new_pending,
                    restart_timer=True,
                    consumed=True,
                )
            else:
                commit = self._pending_char
                self._mode = ComposeMode.PENDING_CONSONANT
                self._current_family = consonant_family
                self._current_order = 6
                self._pending_char = new_pending
                self._last_vowel_key = None
                self._vowel_count = 0
                return ComposeAction(
                    commit_text=commit,
                    preedit_text=new_pending,
                    restart_timer=True,
                    consumed=True,
                )

        # 5. Handle Direct Entry key press (punctuation, digits)
        if direct_char is not None:
            if self._mode == ComposeMode.IDLE:
                return ComposeAction(
                    commit_text=direct_char,
                    preedit_text=None,
                    stop_timer=True,
                    consumed=True,
                )
            else:
                commit = (self._pending_char or "") + direct_char
                self._reset_state()
                return ComposeAction(
                    commit_text=commit,
                    preedit_text=None,
                    stop_timer=True,
                    consumed=True,
                )

        # 6. Handle Vowel key press
        if is_vowel:
            vowel_order = self._vowels[key]

            # Case 6a: In IDLE -> start standalone vowel
            if self._mode == ComposeMode.IDLE:
                self._mode = ComposeMode.PENDING_VOWEL
                self._current_order = vowel_order
                self._pending_char = self._get_standalone_char(vowel_order)
                self._last_vowel_key = key
                self._vowel_count = 1
                return ComposeAction(
                    commit_text=None,
                    preedit_text=self._pending_char,
                    restart_timer=True,
                    consumed=True,
                )

            # Case 6b: In PENDING_CONSONANT
            if self._mode == ComposeMode.PENDING_CONSONANT and self._current_family is not None:
                # If consonant was unvocalized (order 6, vowel_count 0): first vowel press
                if self._vowel_count == 0:
                    self._current_order = vowel_order
                    self._pending_char = self._current_family[vowel_order - 1]
                    self._last_vowel_key = key
                    self._vowel_count = 1
                    return ComposeAction(
                        commit_text=None,
                        preedit_text=self._pending_char,
                        restart_timer=True,
                        consumed=True,
                    )

                # Consonant was already vocalized:
                if key == self._last_vowel_key:
                    # Same vowel pressed again
                    # Check if double-press applies (e.g. KEY_A -> 4th form)
                    # Note: for consonants, double e does NOT turn into 6th form
                    # because the consonant base was already 6th form.
                    if (
                        self._vowel_count == 1
                        and key in self._double_press
                        and self._double_press[key] != 6
                    ):
                        upgraded = self._double_press[key]
                        self._current_order = upgraded
                        self._pending_char = self._current_family[upgraded - 1]
                        self._vowel_count = 2
                        return ComposeAction(
                            commit_text=None,
                            preedit_text=self._pending_char,
                            restart_timer=True,
                            consumed=True,
                        )
                    else:
                        # 3rd vowel press (e.g. h+a+a+a) or 2nd e (h+e+e):
                        # commit consonant, start pending standalone vowel
                        commit = self._pending_char
                        self._mode = ComposeMode.PENDING_VOWEL
                        self._current_family = None
                        self._current_order = vowel_order
                        self._pending_char = self._get_standalone_char(vowel_order)
                        self._last_vowel_key = key
                        self._vowel_count = 1
                        return ComposeAction(
                            commit_text=commit,
                            preedit_text=self._pending_char,
                            restart_timer=True,
                            consumed=True,
                        )
                else:
                    # Different vowel pressed after vocalized consonant (e.g. h+a, then u)
                    # commit consonant, start pending standalone vowel
                    commit = self._pending_char
                    self._mode = ComposeMode.PENDING_VOWEL
                    self._current_family = None
                    self._current_order = vowel_order
                    self._pending_char = self._get_standalone_char(vowel_order)
                    self._last_vowel_key = key
                    self._vowel_count = 1
                    return ComposeAction(
                        commit_text=commit,
                        preedit_text=self._pending_char,
                        restart_timer=True,
                        consumed=True,
                    )

            # Case 6c: In PENDING_VOWEL
            if self._mode == ComposeMode.PENDING_VOWEL:
                if key == self._last_vowel_key:
                    if self._vowel_count == 1 and key in self._double_press:
                        upgraded = self._double_press[key]
                        self._current_order = upgraded
                        self._pending_char = self._get_standalone_char(upgraded)
                        self._vowel_count = 2
                        return ComposeAction(
                            commit_text=None,
                            preedit_text=self._pending_char,
                            restart_timer=True,
                            consumed=True,
                        )
                    else:
                        # 3rd press on standalone vowel (e.g. a+a+a or e+e+e):
                        commit = self._pending_char
                        self._current_order = vowel_order
                        self._pending_char = self._get_standalone_char(vowel_order)
                        self._last_vowel_key = key
                        self._vowel_count = 1
                        return ComposeAction(
                            commit_text=commit,
                            preedit_text=self._pending_char,
                            restart_timer=True,
                            consumed=True,
                        )
                else:
                    # Different vowel pressed (e.g. a, then u):
                    commit = self._pending_char
                    self._current_order = vowel_order
                    self._pending_char = self._get_standalone_char(vowel_order)
                    self._last_vowel_key = key
                    self._vowel_count = 1
                    return ComposeAction(
                        commit_text=commit,
                        preedit_text=self._pending_char,
                        restart_timer=True,
                        consumed=True,
                    )

        # 7. Unmapped / Passthrough key (e.g. Space, unmapped letters, etc.)
        if self._mode != ComposeMode.IDLE and self._pending_char is not None:
            commit = self._pending_char
            self._reset_state()
            return ComposeAction(
                commit_text=commit,
                preedit_text=None,
                stop_timer=True,
                consumed=False,
            )

        return ComposeAction(consumed=False)

    def _get_standalone_char(self, order: int) -> str:
        idx = order - 1
        if 0 <= idx < len(self._standalone_vowels):
            return self._standalone_vowels[idx]
        return ""

    def resolve(
        self,
        key: str | Any,
        shift: bool | Any = False,
        ctrl: bool | Any = False,
        alt: bool | Any = False,
        meta: bool | Any = False,
    ) -> str | None:
        """Backward-compatible resolve matching MappingEngine interface.

        Returns mapped single character or 6th form if mapped, or None.
        """
        if ctrl or alt or meta:
            return None
        if not isinstance(key, str) or key not in ALLOWED_KEYS:
            return None

        direct = self._shift_direct if shift else self._base_direct
        if key in direct:
            return direct[key]

        families = self._shift_families if shift else self._base_families
        if key in families:
            return families[key][5]

        if not shift and key in self._vowels:
            return self._get_standalone_char(self._vowels[key])

        return None
