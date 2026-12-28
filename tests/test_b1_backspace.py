"""Tests for step B1: immediate single-press Backspace behavior at Wayland and X11 offsets."""

from __future__ import annotations

from pathlib import Path
import time

import gi

gi.require_version("IBus", "1.0")
from gi.repository import GLib, IBus
import pytest

from geezkey.ibus.engine import KEY_TO_EVDEV, GeezKeyEngine

_KV = {
    "KEY_H": "h",
    "KEY_E": "e",
    "KEY_U": "u",
    "KEY_C": "c",
    "KEY_A": "a",
    "KEY_L": "l",
    "KEY_BACKSPACE": "BackSpace",
}


def _make_engine(tmp_path: Path):
    engine = GeezKeyEngine(config_dir=tmp_path)
    committed: list[str] = []
    preedits: list[str] = []
    hidden_count = [0]

    engine.commit_text = lambda t: committed.append(
        t.get_text() if hasattr(t, "get_text") else str(t)
    )
    engine.update_preedit_text = lambda t, _c, _v: preedits.append(
        t.get_text() if hasattr(t, "get_text") else str(t)
    )
    engine.hide_preedit_text = lambda: hidden_count.__setitem__(0, hidden_count[0] + 1)
    return engine, committed, preedits, hidden_count


def _send(
    engine: GeezKeyEngine,
    key_name: str,
    offset: int,
    *,
    shift: bool = False,
    ctrl: bool = False,
    release: bool = False,
) -> bool:
    evdev = 14 if key_name == "KEY_BACKSPACE" else KEY_TO_EVDEV[key_name]
    kv_name = _KV[key_name].upper() if (shift and len(_KV[key_name]) == 1) else _KV[key_name]
    keyval = IBus.keyval_from_name(kv_name)
    state = 0
    if shift:
        state |= IBus.ModifierType.SHIFT_MASK
    if ctrl:
        state |= IBus.ModifierType.CONTROL_MASK
    if release:
        state |= IBus.ModifierType.RELEASE_MASK
    return engine.do_process_key_event(keyval, evdev + offset, state)


@pytest.mark.parametrize("offset", [0, 8], ids=["wayland", "x11"])
@pytest.mark.parametrize(
    "case_name,keys,expected_preedit",
    [
        ("a_consonant_pending_h", ["KEY_H"], "ህ"),
        ("b_consonant_growable_vowel_he", ["KEY_H", "KEY_E"], "ሀ"),
        ("d_consonant_sequence_pending_c", ["KEY_C"], "ች"),
        ("e_plain_pending_vowel_e", ["KEY_E"], "አ"),
        ("e_plain_pending_vowel_a", ["KEY_A"], "ኣ"),
    ],
)
def test_backspace_pending_clears_immediately_and_consumes_press_and_release(
    tmp_path: Path, offset: int, case_name: str, keys: list[str], expected_preedit: str
):
    """Pending input: one Backspace clears preedit, cancels timer, and consumes press+release."""
    engine, committed, _preedits, hidden = _make_engine(tmp_path / f"{offset}_{case_name}")
    for k in keys:
        assert _send(engine, k, offset) is True

    assert engine.compose_engine.pending_text == expected_preedit
    assert engine._timeout_source_id is not None

    t0 = time.perf_counter()
    press_consumed = _send(engine, "KEY_BACKSPACE", offset, release=False)
    press_ms = (time.perf_counter() - t0) * 1000
    release_consumed = _send(engine, "KEY_BACKSPACE", offset, release=True)

    assert press_consumed is True
    assert release_consumed is True
    assert press_ms < 20.0
    assert engine.compose_engine.has_pending is False
    assert engine.compose_engine.pending_text is None
    assert engine._timeout_source_id is None
    assert hidden[0] >= 1

    # Timeout callback firing later must not commit a cancelled letter
    engine._on_timeout_cb()
    assert committed == []


@pytest.mark.parametrize("offset", [0, 8], ids=["wayland", "x11"])
def test_backspace_after_committed_syllable_hu_passes_through(tmp_path: Path, offset: int):
    """Case (c): once 'h','u' is committed, one Backspace press+release passes through."""
    engine, committed, _preedits, _hidden = _make_engine(tmp_path / f"hu_{offset}")
    _send(engine, "KEY_H", offset)
    _send(engine, "KEY_U", offset)
    engine._on_timeout_cb()
    assert committed == ["ሁ"]
    assert engine.compose_engine.has_pending is False

    press_consumed = _send(engine, "KEY_BACKSPACE", offset, release=False)
    release_consumed = _send(engine, "KEY_BACKSPACE", offset, release=True)
    assert press_consumed is False
    assert release_consumed is False
    assert committed == ["ሁ"]


@pytest.mark.parametrize("offset", [0, 8], ids=["wayland", "x11"])
def test_backspace_after_shortcut_passes_through(tmp_path: Path, offset: int):
    """Case (f): after Ctrl+Shift+L passes through, one Backspace press+release passes through."""
    engine, committed, _preedits, _hidden = _make_engine(tmp_path / f"chord_{offset}")
    assert _send(engine, "KEY_L", offset, shift=True, ctrl=True) is False
    assert committed == []
    assert engine.compose_engine.has_pending is False

    press_consumed = _send(engine, "KEY_BACKSPACE", offset, release=False)
    release_consumed = _send(engine, "KEY_BACKSPACE", offset, release=True)
    assert press_consumed is False
    assert release_consumed is False
    assert committed == []


@pytest.mark.parametrize("offset", [0, 8], ids=["wayland", "x11"])
def test_type_backspace_wait_longer_than_timeout_nothing_appears(tmp_path: Path, offset: int):
    """Type a pending letter, press Backspace, wait longer than compose timeout -> nothing commits."""
    engine, committed, _preedits, _hidden = _make_engine(tmp_path / f"wait_{offset}")
    engine._compose_timeout_ms = 60

    _send(engine, "KEY_H", offset)
    assert _send(engine, "KEY_BACKSPACE", offset, release=False) is True
    assert _send(engine, "KEY_BACKSPACE", offset, release=True) is True

    # Pump GLib main context past the 60ms timeout
    ctx = GLib.MainContext.default()
    deadline = time.monotonic() + 0.15
    while time.monotonic() < deadline:
        ctx.iteration(False)
        time.sleep(0.01)

    assert committed == []
    assert engine.compose_engine.has_pending is False
