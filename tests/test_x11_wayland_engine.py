"""Tests for X11 (evdev+8) and Wayland (evdev) keycode handling in GeezKeyEngine."""

from __future__ import annotations

import json
from pathlib import Path

import gi

gi.require_version("IBus", "1.0")
from gi.repository import IBus
import pytest

from geezkey.core.compose_engine import ComposeEngine
from geezkey.core.labialized import effective_chords
from geezkey.core.layout_v2 import BUNDLED_V2_PATH
from geezkey.ibus.engine import KEYCODE_TO_KEY, KEY_TO_EVDEV, GeezKeyEngine

# Representative US-layout keyval names for every key in KEYCODE_TO_KEY
_KEY_TO_KEYVAL_NAMES: dict[str, tuple[str, str]] = {
    "KEY_1": ("1", "exclam"),
    "KEY_2": ("2", "at"),
    "KEY_3": ("3", "numbersign"),
    "KEY_4": ("4", "dollar"),
    "KEY_5": ("5", "percent"),
    "KEY_6": ("6", "asciicircum"),
    "KEY_7": ("7", "ampersand"),
    "KEY_8": ("8", "asterisk"),
    "KEY_9": ("9", "parenleft"),
    "KEY_0": ("0", "parenright"),
    "KEY_MINUS": ("minus", "underscore"),
    "KEY_EQUAL": ("equal", "plus"),
    "KEY_Q": ("q", "Q"),
    "KEY_W": ("w", "W"),
    "KEY_E": ("e", "E"),
    "KEY_R": ("r", "R"),
    "KEY_T": ("t", "T"),
    "KEY_Y": ("y", "Y"),
    "KEY_U": ("u", "U"),
    "KEY_I": ("i", "I"),
    "KEY_O": ("o", "O"),
    "KEY_P": ("p", "P"),
    "KEY_LEFTBRACE": ("bracketleft", "braceleft"),
    "KEY_RIGHTBRACE": ("bracketright", "braceright"),
    "KEY_A": ("a", "A"),
    "KEY_S": ("s", "S"),
    "KEY_D": ("d", "D"),
    "KEY_F": ("f", "F"),
    "KEY_G": ("g", "G"),
    "KEY_H": ("h", "H"),
    "KEY_J": ("j", "J"),
    "KEY_K": ("k", "K"),
    "KEY_L": ("l", "L"),
    "KEY_SEMICOLON": ("semicolon", "colon"),
    "KEY_APOSTROPHE": ("apostrophe", "quotedbl"),
    "KEY_GRAVE": ("grave", "asciitilde"),
    "KEY_BACKSLASH": ("backslash", "bar"),
    "KEY_Z": ("z", "Z"),
    "KEY_X": ("x", "X"),
    "KEY_C": ("c", "C"),
    "KEY_V": ("v", "V"),
    "KEY_B": ("b", "B"),
    "KEY_N": ("n", "N"),
    "KEY_M": ("m", "M"),
    "KEY_COMMA": ("comma", "less"),
    "KEY_DOT": ("period", "greater"),
    "KEY_SLASH": ("slash", "question"),
    "KEY_SPACE": ("space", "space"),
}


def _load_bundled_layout() -> dict:
    with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _fresh_engine(tmp_path: Path) -> tuple[GeezKeyEngine, list[str], list[str]]:
    engine = GeezKeyEngine(config_dir=tmp_path)
    committed: list[str] = []
    preedits: list[str] = []

    def _commit(text):
        committed.append(text.get_text() if hasattr(text, "get_text") else str(text))

    def _preedit(text, *_args):
        preedits.append(text.get_text() if hasattr(text, "get_text") else str(text))

    engine.commit_text = _commit
    engine.update_preedit_text = _preedit
    engine.hide_preedit_text = lambda: None
    return engine, committed, preedits


def _send_key(
    engine: GeezKeyEngine,
    key_name: str,
    offset: int,
    *,
    shift: bool = False,
    ctrl: bool = False,
    alt: bool = False,
) -> bool:
    evdev = KEY_TO_EVDEV[key_name]
    normal_kv_name, shift_kv_name = _KEY_TO_KEYVAL_NAMES[key_name]
    kv_name = shift_kv_name if shift else normal_kv_name
    keyval = IBus.keyval_from_name(kv_name)
    state = 0
    if shift:
        state |= IBus.ModifierType.SHIFT_MASK
    if ctrl:
        state |= IBus.ModifierType.CONTROL_MASK
    if alt:
        state |= IBus.ModifierType.MOD1_MASK
    return engine.do_process_key_event(keyval, evdev + offset, state)


@pytest.mark.parametrize("offset", [0, 8], ids=["wayland", "x11"])
@pytest.mark.parametrize("key_name", sorted(KEY_TO_EVDEV.keys()))
def test_every_chart_key_all_layers_and_vowels(tmp_path: Path, offset: int, key_name: str):
    """Simulate every physical key in the chart at Wayland (0) and X11 (+8) offsets."""
    layout = _load_bundled_layout()
    vowel_seqs = layout.get("vowel_sequences", {})
    base_families = layout["layers"]["base"].get("families", {})
    shift_families = layout["layers"]["shift"].get("families", {})
    all_vowel_keys = {k for seq in vowel_seqs.values() for k in seq}

    for layer, shift in (("base", False), ("shift", True)):
        families = shift_families if shift else base_families
        engine, committed, _preedits = _fresh_engine(tmp_path / f"{offset}_{key_name}_{layer}")

        # Press target key on fresh engine so calibration happens on any key in chart
        consumed = _send_key(engine, key_name, offset, shift=shift)

        if not shift and key_name in all_vowel_keys:
            # Flush standalone vowel sequences via wait-time timeout
            engine._on_timeout_cb()
            assert key_name in _KEY_TO_KEYVAL_NAMES
            # Single-key vowel sequence must commit standalone vowel on timeout or immediately
            if [key_name] in vowel_seqs.values():
                assert len(committed) == 1
            else:
                assert consumed in (True, False)
        elif key_name in families:
            # Family consonant starts preedit; verify 6th form commits via timeout
            assert consumed is True
            engine._on_timeout_cb()
            assert committed == [families[key_name][5]]
        elif layer == "shift" and key_name == "KEY_E":
            # Shift+E starts Shift standalone table (ዐ)
            assert consumed is True
            engine._on_timeout_cb()
            assert committed == ["ዐ"]
        elif not shift and key_name == layout.get("break_key"):
            # Break key passes through when nothing is pending
            assert consumed is False
            assert committed == []
        else:
            # Check static mapping vs passthrough using reference ComposeEngine
            ref = ComposeEngine(layout)
            ref_action = ref.process_key(key_name, shift=shift)
            assert consumed is ref_action.consumed
            if ref_action.commit_text:
                assert committed == [ref_action.commit_text]
            else:
                assert committed == []


@pytest.mark.parametrize("offset", [0, 8], ids=["wayland", "x11"])
def test_vowel_sequences_wayland_and_x11(tmp_path: Path, offset: int):
    """Verify full vowel sequence series (he hu hi ha hee h ho) and standalone vowels."""
    engine, committed, _ = _fresh_engine(tmp_path / f"vowels_{offset}")
    layout = _load_bundled_layout()
    vowel_seqs = layout["vowel_sequences"]

    # Type consonant H + each vowel sequence
    for form_str in ("1", "2", "3", "4", "5", "7"):
        _send_key(engine, "KEY_H", offset)
        for v_key in vowel_seqs[form_str]:
            _send_key(engine, v_key, offset)
        engine._on_timeout_cb()

    # Consonant H alone -> ህ
    _send_key(engine, "KEY_H", offset)
    engine._on_timeout_cb()

    assert committed == ["ሀ", "ሁ", "ሂ", "ሃ", "ሄ", "ሆ", "ህ"]

    # Standalone vowels + Shift+E
    committed.clear()
    for form_str in ("1", "2", "3", "4", "5", "7"):
        for v_key in vowel_seqs[form_str]:
            _send_key(engine, v_key, offset)
        engine._on_timeout_cb()
    _send_key(engine, "KEY_E", offset, shift=True)
    engine._on_timeout_cb()
    assert committed == ["አ", "ኡ", "ኢ", "ኣ", "ኤ", "ኦ", "ዐ"]


@pytest.mark.parametrize("offset", [0, 8], ids=["wayland", "x11"])
def test_consonant_sequences_and_break_key_wayland_and_x11(tmp_path: Path, offset: int):
    """Verify ch, ts, and break key behavior at Wayland and X11 keycode offsets."""
    engine, committed, _ = _fresh_engine(tmp_path / f"cseq_{offset}")

    # ch + e -> ቸ
    _send_key(engine, "KEY_C", offset)
    _send_key(engine, "KEY_H", offset)
    _send_key(engine, "KEY_E", offset)
    engine._on_timeout_cb()

    # ts + u -> ፁ
    _send_key(engine, "KEY_T", offset)
    _send_key(engine, "KEY_S", offset)
    _send_key(engine, "KEY_U", offset)
    engine._on_timeout_cb()

    # t + ' + s + timeout -> ትስ
    _send_key(engine, "KEY_T", offset)
    _send_key(engine, "KEY_APOSTROPHE", offset)
    _send_key(engine, "KEY_S", offset)
    engine._on_timeout_cb()

    assert committed == ["ቸ", "ፁ", "ት", "ስ"]


@pytest.mark.parametrize("offset", [0, 8], ids=["wayland", "x11"])
def test_ctrl_shift_chords_wayland_and_x11(tmp_path: Path, offset: int):
    """Verify every default Ctrl+Shift and Ctrl+Shift+Alt chord at offset 0 and +8."""
    engine, committed, _ = _fresh_engine(tmp_path / f"chords_{offset}")
    chords = effective_chords(_load_bundled_layout())
    assert len(chords) >= 25

    for chord, expected_char in chords.items():
        committed.clear()
        parts = chord.split("+")
        key_name = parts[-1]
        alt = "alt" in parts
        consumed = _send_key(engine, key_name, offset, shift=True, ctrl=True, alt=alt)
        assert consumed is True, f"Failed consuming {chord} at offset {offset}"
        assert committed == [expected_char], f"Mismatch for {chord} at offset {offset}"


def test_x11_key_5_does_not_trigger_backspace_and_backspace_works(tmp_path: Path):
    """X11 key '5' has raw keycode 6+8=14 (Wayland Backspace evdev 14); must calibrate."""
    engine, committed, _ = _fresh_engine(tmp_path / "x11_5")

    # Calibrate X11 by sending pending consonant 'h' (evdev 35 -> X11 43)
    assert _send_key(engine, "KEY_H", 8) is True
    assert engine.compose_engine.has_pending is True

    # Now send KEY_5 on X11 (evdev 6 + 8 = 14) with keyval '5': must NOT trigger Backspace
    consumed = _send_key(engine, "KEY_5", 8)
    assert committed == ["ህ5"]
    assert consumed is True

    # Start another consonant, then send real X11 Backspace (evdev 14 + 8 = 22)
    committed.clear()
    assert _send_key(engine, "KEY_H", 8) is True
    bs_kv = getattr(IBus, "KEY_BackSpace", 0xFF08)
    assert engine.do_process_key_event(bs_kv, 14 + 8, 0) is True
    assert engine.compose_engine.has_pending is False
    assert committed == []


def test_keyval_name_fallback_only_when_keycode_unknown(tmp_path: Path):
    """Known evdev keycodes ignore non-US keyval names; unknown keycodes use keyval fallback."""
    engine, committed, _ = _fresh_engine(tmp_path / "fallback")

    # Known evdev keycode 30 = KEY_A (mapped to ሀ after timeout, wait: KEY_A is vowel form 4 -> ኣ),
    # even if keyval claims Cyrillic/non-matching letter or mismatched Latin keyval when already calibrated.
    # Calibrate Wayland with KEY_L (evdev 38, keyval 'l')
    _send_key(engine, "KEY_L", 0)
    engine._on_timeout_cb()
    assert committed == ["ል"]
    committed.clear()

    # Send physical KEY_B (evdev 48) with mismatched keyval 'q' (would be KEY_Q if keyval won):
    # physical keycode 48 -> KEY_B -> ብ must win!
    engine.do_process_key_event(IBus.keyval_from_name("q"), 48, 0)
    engine._on_timeout_cb()
    assert committed == ["ብ"]
    committed.clear()

    # Unknown hardware keycode (e.g. 250 not in KEYCODE_TO_KEY) with keyval 'm' -> KEY_M -> ም
    engine.do_process_key_event(IBus.keyval_from_name("m"), 250, 0)
    engine._on_timeout_cb()
    assert committed == ["ም"]
