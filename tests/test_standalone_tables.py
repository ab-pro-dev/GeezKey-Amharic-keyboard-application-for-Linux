"""Tests for step V1: customizable standalone vowel-family tables."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import gi

gi.require_version("IBus", "1.0")
from gi.repository import IBus
import pytest

from geezkey.core.compose_engine import ComposeEngine
from geezkey.core.config_manager import ConfigManager
from geezkey.core.layout_manager import export_layout, import_layout
from geezkey.core.layout_v2 import BUNDLED_V2_PATH, validate_layout_v2
from geezkey.core.standalone_tables import (
    DEFAULT_STANDALONE_FAMILIES,
    DEFAULT_STANDALONE_SEQUENCES,
    add_standalone_table,
    set_standalone_family,
    set_standalone_sequence,
)
from geezkey.core.v2_editor import V2LayoutEditSession
from geezkey.ibus.engine import KEY_TO_EVDEV, GeezKeyEngine

_KV = {
    "KEY_A": "a",
    "KEY_E": "e",
    "KEY_H": "h",
    "KEY_I": "i",
    "KEY_L": "l",
    "KEY_M": "m",
    "KEY_O": "o",
    "KEY_S": "s",
    "KEY_U": "u",
}


def _load_default_layout() -> dict:
    with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _fresh_engine(tmp_path: Path):
    engine = GeezKeyEngine(config_dir=tmp_path)
    committed: list[str] = []
    engine.commit_text = lambda t: committed.append(
        t.get_text() if hasattr(t, "get_text") else str(t)
    )
    engine.update_preedit_text = lambda *_args: None
    engine.hide_preedit_text = lambda: None
    return engine, committed


def _send(engine: GeezKeyEngine, key_name: str, offset: int, *, shift: bool = False) -> bool:
    evdev = KEY_TO_EVDEV[key_name]
    kv_name = _KV[key_name].upper() if shift else _KV[key_name]
    keyval = IBus.keyval_from_name(kv_name)
    state = IBus.ModifierType.SHIFT_MASK if shift else 0
    return engine.do_process_key_event(keyval, evdev + offset, state)


_FOURTEEN_SPELLINGS = [
    ("e", [("KEY_E", False)], "አ"),
    ("u", [("KEY_U", False)], "ኡ"),
    ("i", [("KEY_I", False)], "ኢ"),
    ("a", [("KEY_A", False)], "ኣ"),
    ("ee", [("KEY_E", False), ("KEY_E", False)], "ኤ"),
    ("aa", [("KEY_A", False), ("KEY_A", False)], "እ"),
    ("o", [("KEY_O", False)], "ኦ"),
    ("Shift+e", [("KEY_E", True)], "ዐ"),
    ("Shift+u", [("KEY_U", True)], "ዑ"),
    ("Shift+i", [("KEY_I", True)], "ዒ"),
    ("Shift+a", [("KEY_A", True)], "ዓ"),
    ("Shift+e Shift+e", [("KEY_E", True), ("KEY_E", True)], "ዔ"),
    ("Shift+a Shift+a", [("KEY_A", True), ("KEY_A", True)], "ዕ"),
    ("Shift+o", [("KEY_O", True)], "ዖ"),
]


@pytest.mark.parametrize("offset", [0, 8], ids=["wayland", "x11"])
@pytest.mark.parametrize("label,steps,expected", _FOURTEEN_SPELLINGS)
def test_14_standalone_spellings_wayland_and_x11(
    tmp_path: Path, offset: int, label: str, steps: list[tuple[str, bool]], expected: str
):
    """All 14 plain and Shift vowel spellings type expected Ethiopic chars at both offsets."""
    engine, committed = _fresh_engine(tmp_path / f"{offset}_{label.replace(' ', '_')}")
    for key_name, shift in steps:
        assert _send(engine, key_name, offset, shift=shift) is True
    engine._on_timeout_cb()
    assert committed == [expected]


@pytest.mark.parametrize("offset", [0, 8], ids=["wayland", "x11"])
def test_consonant_typing_selam_and_h_series_unchanged(tmp_path: Path, offset: int):
    """Consonant typing ('selam' and 'he hu hi ha hee h ho') stays identical."""
    engine, committed = _fresh_engine(tmp_path / f"cons_{offset}")
    for k in ("KEY_S", "KEY_E", "KEY_L", "KEY_A", "KEY_M"):
        assert _send(engine, k, offset) is True
    engine._on_timeout_cb()
    assert "".join(committed) == "ሰላም"

    committed.clear()
    for seq in (
        ("KEY_H", "KEY_E"),
        ("KEY_H", "KEY_U"),
        ("KEY_H", "KEY_I"),
        ("KEY_H", "KEY_A"),
        ("KEY_H", "KEY_E", "KEY_E"),
        ("KEY_H",),
        ("KEY_H", "KEY_O"),
    ):
        for k in seq:
            assert _send(engine, k, offset) is True
        engine._on_timeout_cb()
    assert committed == ["ሀ", "ሁ", "ሂ", "ሃ", "ሄ", "ህ", "ሆ"]


def test_old_layout_without_standalone_tables_unchanged():
    """Old layouts without standalone_tables preserve Shift+E='እ' and double-a='ኣኣ'."""
    old_layout = _load_default_layout()
    old_layout.pop("standalone_tables", None)
    old_layout["layers"]["shift"]["KEY_E"] = "እ"

    ce = ComposeEngine(old_layout)
    # Plain e -> አ, ee -> ኤ
    ce.process_key("KEY_E")
    assert ce.on_timeout().commit_text == "አ"
    ce.process_key("KEY_E")
    ce.process_key("KEY_E")
    assert ce.on_timeout().commit_text == "ኤ"
    # aa -> ኣ then ኣ
    act1 = ce.process_key("KEY_A")
    assert act1.preedit_text == "ኣ"
    act2 = ce.process_key("KEY_A")
    assert act2.commit_text == "ኣ"
    assert ce.on_timeout().commit_text == "ኣ"
    # Shift+E -> እ directly, Shift+U -> passthrough
    act_se = ce.process_key("KEY_E", shift=True)
    assert act_se.commit_text == "እ"
    act_su = ce.process_key("KEY_U", shift=True)
    assert act_su.consumed is False


def test_custom_swap_of_two_families_and_sequence_swap():
    """Swapping the two standalone families and swapping sequences inside a table works."""
    layout = _load_default_layout()
    ok1, _ = set_standalone_family(layout, "normal", list(DEFAULT_STANDALONE_FAMILIES["shift"]))
    ok2, _ = set_standalone_family(layout, "shift", list(DEFAULT_STANDALONE_FAMILIES["normal"]))
    assert ok1 and ok2

    ce = ComposeEngine(layout)
    ce.process_key("KEY_E")
    assert ce.on_timeout().commit_text == "ዐ"
    ce.process_key("KEY_A")
    ce.process_key("KEY_A")
    assert ce.on_timeout().commit_text == "ዕ"
    ce.process_key("KEY_E", shift=True)
    assert ce.on_timeout().commit_text == "አ"
    ce.process_key("KEY_A", shift=True)
    ce.process_key("KEY_A", shift=True)
    assert ce.on_timeout().commit_text == "እ"

    # Sequence swap inside normal table: conflict refused unless allow_swap=True
    ok_ref, msg, conflict_form = set_standalone_sequence(layout, "normal", 1, ["KEY_U"], allow_swap=False)
    assert not ok_ref
    assert conflict_form == 2
    assert "Form 2" in msg
    ok_swap, _, _ = set_standalone_sequence(layout, "normal", 1, ["KEY_U"], allow_swap=True)
    assert ok_swap


def test_import_export_round_trip_preserves_standalone_tables(tmp_path: Path):
    """Exporting and importing a layout retains standalone_tables."""
    cm = ConfigManager(tmp_path / "cfg")
    cm.ensure_initialized()
    layout = _load_default_layout()
    layout["name"] = "Standalone Export Test"
    set_standalone_family(layout, "normal", list(DEFAULT_STANDALONE_FAMILIES["shift"]))
    assert cm.save_layout("st_test", layout).ok

    out_file = tmp_path / "st_test.json"
    assert export_layout(cm, "st_test", out_file).ok
    assert import_layout(cm, out_file, new_name="st_imported").ok

    loaded, res = cm.load_layout("st_imported")
    assert res.ok
    assert loaded["standalone_tables"] == layout["standalone_tables"]


def test_standalone_tables_validation_rejects_bad_inputs():
    """Import validation rejects malformed standalone_tables with clear messages."""
    base = _load_default_layout()

    bad_layer = copy.deepcopy(base)
    bad_layer["standalone_tables"][0]["layer"] = "ctrl"
    res = validate_layout_v2(bad_layer)
    assert not res.ok and any("standalone_tables" in e for e in res.errors)

    bad_fam = copy.deepcopy(base)
    bad_fam["standalone_tables"][0]["family"] = ["አ", "ኡ"]
    res = validate_layout_v2(bad_fam)
    assert not res.ok and any("7 characters" in e for e in res.errors)

    bad_dup_seq = copy.deepcopy(base)
    bad_dup_seq["standalone_tables"][0]["sequences"]["2"] = ["KEY_E"]
    res = validate_layout_v2(bad_dup_seq)
    assert not res.ok and any("duplicate sequence" in e for e in res.errors)

    bad_cons_key = copy.deepcopy(base)
    bad_cons_key["standalone_tables"][0]["sequences"]["1"] = ["KEY_B"]
    res = validate_layout_v2(bad_cons_key)
    assert not res.ok and any("consonant family" in e for e in res.errors)


def test_add_table_fills_defaults_and_reset_restores_default():
    """Adding a missing standalone table fills defaults, and reset restores bundled defaults."""
    old = _load_default_layout()
    old.pop("standalone_tables", None)

    ok, _ = add_standalone_table(old, "normal")
    assert ok
    ok2, _ = add_standalone_table(old, "shift")
    assert ok2
    assert len(old["standalone_tables"]) == 2
    assert old["standalone_tables"][0]["family"] == DEFAULT_STANDALONE_FAMILIES["normal"]
    assert old["standalone_tables"][0]["sequences"] == DEFAULT_STANDALONE_SEQUENCES
    assert old["standalone_tables"][1]["family"] == DEFAULT_STANDALONE_FAMILIES["shift"]

    session = V2LayoutEditSession(old, _load_default_layout())
    session.set_standalone_family("normal", list(DEFAULT_STANDALONE_FAMILIES["shift"]))
    session.reset_vowel_keys()
    assert session.get_standalone_table("normal")["family"] == DEFAULT_STANDALONE_FAMILIES["normal"]
