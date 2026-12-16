"""Tests for consonant sequences (digraphs/trigraphs) and break key (Step L4)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from geezkey.core.compose_engine import ComposeEngine, ComposeMode
from geezkey.core.config_manager import ConfigManager
from geezkey.core.consonant_sequences import get_break_key, get_consonant_sequences
from geezkey.core.layout_manager import (
    export_layout,
    import_layout,
    install_bundled_v2_layout,
)
from geezkey.core.layout_v2 import BUNDLED_V2_PATH, validate_layout_v2
from geezkey.core.v2_editor import V2LayoutEditSession


def _load_default_layout() -> dict:
    with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _type_keys(engine: ComposeEngine, keys: list[str]) -> str:
    committed: list[str] = []
    for k in keys:
        act = engine.process_key(k)
        if act.commit_text:
            committed.append(act.commit_text)
    fin = engine.commit_pending()
    if fin.commit_text:
        committed.append(fin.commit_text)
    return "".join(committed)


def test_ch_plus_all_vowel_forms_gives_che_family() -> None:
    layout = _load_default_layout()
    eng = ComposeEngine(layout)

    assert _type_keys(eng, ["KEY_C", "KEY_H", "KEY_E"]) == "ቸ"
    eng.reset()
    assert _type_keys(eng, ["KEY_C", "KEY_H", "KEY_U"]) == "ቹ"
    eng.reset()
    assert _type_keys(eng, ["KEY_C", "KEY_H", "KEY_I"]) == "ቺ"
    eng.reset()
    assert _type_keys(eng, ["KEY_C", "KEY_H", "KEY_A"]) == "ቻ"
    eng.reset()
    assert _type_keys(eng, ["KEY_C", "KEY_H", "KEY_E", "KEY_E"]) == "ቼ"
    eng.reset()
    assert _type_keys(eng, ["KEY_C", "KEY_H"]) == "ች"
    eng.reset()
    assert _type_keys(eng, ["KEY_C", "KEY_H", "KEY_O"]) == "ቾ"


def test_ts_gives_tse_family() -> None:
    layout = _load_default_layout()
    eng = ComposeEngine(layout)

    assert _type_keys(eng, ["KEY_T", "KEY_S", "KEY_E"]) == "ፀ"
    eng.reset()
    assert _type_keys(eng, ["KEY_T", "KEY_S", "KEY_U"]) == "ፁ"
    eng.reset()
    assert _type_keys(eng, ["KEY_T", "KEY_S", "KEY_I"]) == "ፂ"
    eng.reset()
    assert _type_keys(eng, ["KEY_T", "KEY_S", "KEY_A"]) == "ፃ"
    eng.reset()
    assert _type_keys(eng, ["KEY_T", "KEY_S", "KEY_E", "KEY_E"]) == "ፄ"
    eng.reset()
    assert _type_keys(eng, ["KEY_T", "KEY_S"]) == "ፅ"
    eng.reset()
    assert _type_keys(eng, ["KEY_T", "KEY_S", "KEY_O"]) == "ፆ"


def test_break_key_separates_t_and_s() -> None:
    layout = _load_default_layout()
    eng = ComposeEngine(layout)

    act_t = eng.process_key("KEY_T")
    assert act_t.preedit_text == "ት"
    act_brk = eng.process_key("KEY_APOSTROPHE")
    assert act_brk.commit_text == "ት"
    assert act_brk.preedit_text is None
    assert act_brk.consumed is True
    assert eng.mode == ComposeMode.IDLE

    act_s = eng.process_key("KEY_S")
    assert act_s.preedit_text == "ስ"
    fin = eng.commit_pending()
    assert fin.commit_text == "ስ"

    # Break key when nothing is pending passes through normally
    eng.reset()
    act_idle_brk = eng.process_key("KEY_APOSTROPHE")
    assert act_idle_brk.consumed is False
    assert act_idle_brk.commit_text is None


def test_c_alone_t_alone_and_c_then_k_unchanged() -> None:
    layout = _load_default_layout()
    eng = ComposeEngine(layout)

    assert _type_keys(eng, ["KEY_C"]) == "ች"
    eng.reset()
    assert _type_keys(eng, ["KEY_T"]) == "ት"
    eng.reset()

    # c then k behaves as today: commits ች, starts pending ክ
    eng.process_key("KEY_C")
    act_k = eng.process_key("KEY_K")
    assert act_k.commit_text == "ች"
    assert act_k.preedit_text == "ክ"


def test_layout_without_fields_types_identically() -> None:
    layout = _load_default_layout()
    layout.pop("consonant_sequences", None)
    layout.pop("break_key", None)

    res = validate_layout_v2(layout)
    assert res.ok is True

    eng = ComposeEngine(layout)
    # Without consonant_sequences, c+h commits ች and starts ህ
    eng.process_key("KEY_C")
    act_h = eng.process_key("KEY_H")
    assert act_h.commit_text == "ች"
    assert act_h.preedit_text == "ህ"


def test_validation_rejects_consonant_sequence_and_break_key_violations() -> None:
    base = _load_default_layout()

    # 1. Duplicate sequence
    dup = copy.deepcopy(base)
    dup["consonant_sequences"].append(
        {"keys": ["KEY_C", "KEY_H"], "target": {"key": "KEY_B", "layer": "base"}}
    )
    res = validate_layout_v2(dup)
    assert not res.ok
    assert any("duplicate consonant sequence" in e.lower() for e in res.errors)

    # 2. Key in sequence without Normal-layer family (KEY_A has no base family)
    no_fam = copy.deepcopy(base)
    no_fam["consonant_sequences"].append(
        {"keys": ["KEY_C", "KEY_A"], "target": {"key": "KEY_C", "layer": "base"}}
    )
    res = validate_layout_v2(no_fam)
    assert not res.ok
    assert any("must have a consonant family on the normal layer" in e.lower() for e in res.errors)

    # 3. Target without a family (KEY_SEMICOLON shift is direct "፡", not family)
    bad_tgt = copy.deepcopy(base)
    bad_tgt["consonant_sequences"].append(
        {"keys": ["KEY_B", "KEY_H"], "target": {"key": "KEY_SEMICOLON", "layer": "shift"}}
    )
    res = validate_layout_v2(bad_tgt)
    assert not res.ok
    assert any("must have a consonant family" in e.lower() for e in res.errors)

    # 4. Break key with a family
    brk_fam = copy.deepcopy(base)
    brk_fam["break_key"] = "KEY_B"
    res = validate_layout_v2(brk_fam)
    assert not res.ok
    assert any("cannot have a consonant family" in e.lower() for e in res.errors)

    # 5. Break key is a vowel-sequence key
    brk_vow = copy.deepcopy(base)
    brk_vow["break_key"] = "KEY_U"
    res = validate_layout_v2(brk_vow)
    assert not res.ok
    assert any("vowel-sequence key" in e.lower() for e in res.errors)


def test_import_export_round_trip(tmp_path: Path) -> None:
    cm = ConfigManager(tmp_path / "cfg")
    cm.ensure_initialized()
    install_bundled_v2_layout(cm, "vowel")

    export_file = tmp_path / "exported.json"
    exp_res = export_layout(cm, "vowel", export_file)
    assert exp_res.ok is True, exp_res.message

    imp_res = import_layout(cm, export_file, new_name="imported_l4")
    assert imp_res.ok is True, imp_res.message

    loaded, _ = cm.load_layout("imported_l4")
    assert loaded is not None
    cseqs = get_consonant_sequences(loaded)
    assert any(e["keys"] == ["KEY_C", "KEY_H"] for e in cseqs)
    assert any(e["keys"] == ["KEY_T", "KEY_S"] for e in cseqs)
    assert get_break_key(loaded) == "KEY_APOSTROPHE"


def test_restore_default_and_reset_all_have_ch_ts_and_break_key(tmp_path: Path) -> None:
    cm = ConfigManager(tmp_path / "cfg2")
    cm.ensure_initialized()
    ok, msg = install_bundled_v2_layout(cm, "vowel")
    assert ok is True, msg

    data, _ = cm.load_layout("vowel")
    assert data is not None
    session = V2LayoutEditSession(data)

    # Modify and then reset_all
    session.remove_consonant_sequence(0)
    session.set_break_key(None)
    assert len(session.get_consonant_sequences()) == 1
    assert session.get_break_key() is None

    session.reset_all()
    cseqs = session.get_consonant_sequences()
    assert len(cseqs) == 2
    assert cseqs[0]["keys"] == ["KEY_C", "KEY_H"]
    assert cseqs[1]["keys"] == ["KEY_T", "KEY_S"]
    assert session.get_break_key() == "KEY_APOSTROPHE"
