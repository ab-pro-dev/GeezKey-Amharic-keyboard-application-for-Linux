"""Tests for vowel key sequences (Step L3b)."""

from __future__ import annotations

import copy
import json

from geezkey.app.assignments_page import get_v2_key_shortcuts
from geezkey.app.home_page import get_quick_guide_data, get_try_it_hint
from geezkey.core.compose_engine import ComposeEngine, ComposeMode
from geezkey.core.layout_v2 import BUNDLED_V2_PATH, validate_layout_v2
from geezkey.core.v2_editor import V2LayoutEditSession
from geezkey.core.vowels import get_all_vowel_keys, get_vowel_sequences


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


def test_default_typing_unchanged() -> None:
    layout = _load_default_layout()
    eng = ComposeEngine(layout)
    assert _type_keys(eng, ["KEY_H", "KEY_E"]) == "ሀ"
    eng.reset()
    assert _type_keys(eng, ["KEY_H", "KEY_U"]) == "ሁ"
    eng.reset()
    assert _type_keys(eng, ["KEY_H", "KEY_I"]) == "ሂ"
    eng.reset()
    assert _type_keys(eng, ["KEY_H", "KEY_A"]) == "ሃ"
    eng.reset()
    assert _type_keys(eng, ["KEY_H", "KEY_E", "KEY_E"]) == "ሄ"
    eng.reset()
    assert _type_keys(eng, ["KEY_H"]) == "ህ"
    eng.reset()
    assert _type_keys(eng, ["KEY_H", "KEY_O"]) == "ሆ"
    eng.reset()
    assert _type_keys(eng, ["KEY_E"]) == "አ"
    eng.reset()
    assert _type_keys(eng, ["KEY_A"]) == "ኣ"
    eng.reset()
    # "selam" -> ሰላም
    assert _type_keys(eng, ["KEY_S", "KEY_E", "KEY_L", "KEY_A", "KEY_M"]) == "ሰላም"
    eng.reset()
    # aa -> እ, Shift+E -> ዐ (standalone tables)
    assert _type_keys(eng, ["KEY_A", "KEY_A"]) == "እ"
    eng.reset()
    eng.process_key("KEY_E", shift=True)
    assert eng.on_timeout().commit_text == "ዐ"


def test_form1_e_form4_a_form5_ee() -> None:
    layout = _load_default_layout()
    session = V2LayoutEditSession(layout)

    # Set Form 5 = E E, Form 1 = E, Form 4 = A
    ok, msg, _ = session.set_vowel_sequence(5, ["KEY_E", "KEY_E"])
    assert ok is True, msg
    ok, msg, _ = session.set_vowel_sequence(1, ["KEY_E"])
    assert ok is True, msg
    ok, msg, _ = session.set_vowel_sequence(4, ["KEY_A"])
    assert ok is True, msg

    custom = session.to_layout_dict()
    assert "vowel_sequences" in custom
    assert "vowels" not in custom
    assert "double_press" not in custom

    eng = ComposeEngine(custom)
    assert _type_keys(eng, ["KEY_H", "KEY_E"]) == "ሀ"
    eng.reset()
    assert _type_keys(eng, ["KEY_H", "KEY_E", "KEY_E"]) == "ሄ"
    eng.reset()
    assert _type_keys(eng, ["KEY_H", "KEY_A"]) == "ሃ"


def test_standalone_ee_gives_e5() -> None:
    layout = _load_default_layout()
    session = V2LayoutEditSession(layout)
    session.set_vowel_sequence(5, ["KEY_E", "KEY_E"])
    session.set_vowel_sequence(1, ["KEY_E"])
    session.set_vowel_sequence(4, ["KEY_A"])
    custom = session.to_layout_dict()

    eng = ComposeEngine(custom)
    assert _type_keys(eng, ["KEY_E", "KEY_E"]) == "ኤ"
    eng.reset()
    assert _type_keys(eng, ["KEY_E"]) == "አ"


def test_three_key_sequence() -> None:
    layout = _load_default_layout()
    session = V2LayoutEditSession(layout)
    ok, msg, _ = session.set_vowel_sequence(7, ["KEY_O", "KEY_O", "KEY_O"])
    assert ok is True, msg
    ok_st, msg_st, _ = session.set_standalone_sequence("normal", 7, ["KEY_O", "KEY_O", "KEY_O"])
    assert ok_st is True, msg_st
    custom = session.to_layout_dict()

    eng = ComposeEngine(custom)
    assert _type_keys(eng, ["KEY_H", "KEY_O", "KEY_O", "KEY_O"]) == "ሆ"
    eng.reset()
    assert _type_keys(eng, ["KEY_O", "KEY_O", "KEY_O"]) == "ኦ"


def test_waiting_prefix_followed_by_consonant() -> None:
    layout = _load_default_layout()
    session = V2LayoutEditSession(layout)
    session.set_vowel_sequence(5, ["KEY_E", "KEY_E"])
    session.set_vowel_sequence(1, ["KEY_E"])
    session.set_vowel_sequence(4, ["KEY_A"])
    custom = session.to_layout_dict()

    eng = ComposeEngine(custom)
    eng.process_key("KEY_H")
    act_e = eng.process_key("KEY_E")
    assert act_e.preedit_text == "ሀ"
    # Followed by consonant B -> commits longest complete (ሀ) and starts ብ
    act_b = eng.process_key("KEY_B")
    assert act_b.commit_text == "ሀ"
    assert act_b.preedit_text == "ብ"
    assert eng.mode == ComposeMode.PENDING_CONSONANT


def test_unfinished_sequence_falls_back() -> None:
    layout = _load_default_layout()
    session = V2LayoutEditSession(layout)
    session.clear("base", "KEY_COMMA")
    # Sequence ["KEY_O", "KEY_COMMA"] where KEY_O is NOT a complete form by itself
    ok, msg, _ = session.set_vowel_sequence(7, ["KEY_O", "KEY_COMMA"])
    assert ok is True, msg
    custom = session.to_layout_dict()

    eng = ComposeEngine(custom)
    eng.process_key("KEY_H")
    eng.process_key("KEY_O")  # prefix only, nothing complete
    act_b = eng.process_key("KEY_B")
    assert act_b.commit_text == "ህo"
    assert act_b.preedit_text == "ብ"

    # Also test timeout fallback
    eng.reset()
    eng.process_key("KEY_H")
    eng.process_key("KEY_O")
    act_to = eng.on_timeout()
    assert act_to.commit_text == "ህo"
    assert eng.mode == ComposeMode.IDLE


def test_swap_sequences() -> None:
    layout = _load_default_layout()
    session = V2LayoutEditSession(layout)

    ok, _, conflict = session.set_vowel_sequence(2, ["KEY_I"], allow_swap=False)
    assert ok is False
    assert conflict == 3

    ok, _, conflict = session.set_vowel_sequence(2, ["KEY_I"], allow_swap=True)
    assert ok is True
    assert conflict is None
    seqs = session.get_vowel_sequences()
    assert seqs[2] == ["KEY_I"]
    assert seqs[3] == ["KEY_U"]
    assert seqs[1] == ["KEY_E"]


def test_family_key_refused() -> None:
    layout = _load_default_layout()
    session = V2LayoutEditSession(layout)

    # 1. Using a family key (KEY_H) in a vowel sequence is refused
    ok, msg, conflict = session.set_vowel_sequence(1, ["KEY_H"])
    assert ok is False
    assert conflict is None
    assert "family" in msg.lower()

    # 2. Assigning a family to any key used in a sequence is refused
    session.clear("base", "KEY_COMMA")
    session.set_vowel_sequence(7, ["KEY_O", "KEY_COMMA"])
    assert "KEY_COMMA" in get_all_vowel_keys(session._current)
    ok, msg = session.set_family("base", "KEY_COMMA", ["በ", "ቡ", "ቢ", "ባ", "ቤ", "ብ", "ቦ"])
    assert ok is False
    assert msg == "This key is a vowel key. Change it in Vowel keys first."


def test_import_validation_rejects_sequence_violations() -> None:
    base = _load_default_layout()
    session = V2LayoutEditSession(base)
    valid_vseq = session.to_layout_dict()

    # 1. Form 6 in vowel_sequences
    bad_f6 = copy.deepcopy(valid_vseq)
    bad_f6["vowel_sequences"]["6"] = ["KEY_W"]
    res = validate_layout_v2(bad_f6)
    assert not res.ok
    assert any("form 6" in e.lower() for e in res.errors)

    # 2. Empty sequence or >3 keys
    bad_len = copy.deepcopy(valid_vseq)
    bad_len["vowel_sequences"]["7"] = ["KEY_O", "KEY_O", "KEY_O", "KEY_O"]
    res = validate_layout_v2(bad_len)
    assert not res.ok
    assert any("1 to 3 keys" in e.lower() for e in res.errors)

    # 3. Duplicate sequence across forms
    bad_dup = copy.deepcopy(valid_vseq)
    bad_dup["vowel_sequences"]["7"] = ["KEY_A"]
    res = validate_layout_v2(bad_dup)
    assert not res.ok
    assert any("multiple forms" in e.lower() for e in res.errors)

    # 4. Family on Normal layer for a key used in vowel_sequences
    bad_fam = copy.deepcopy(valid_vseq)
    bad_fam["layers"]["base"]["KEY_U"] = ["በ", "ቡ", "ቢ", "ባ", "ቤ", "ብ", "ቦ"]
    res = validate_layout_v2(bad_fam)
    assert not res.ok
    assert any("cannot have a consonant family" in e.lower() for e in res.errors)


def test_quick_guide_and_tiles_follow_sequences() -> None:
    layout = _load_default_layout()
    session = V2LayoutEditSession(layout)
    session.set_vowel_sequence(5, ["KEY_E", "KEY_E"])
    session.set_vowel_sequence(1, ["KEY_E"])
    session.set_vowel_sequence(4, ["KEY_A"])
    custom = session.to_layout_dict()

    qg = get_quick_guide_data(custom)
    assert qg == [
        ("h+e", "ሀ"),
        ("h+u", "ሁ"),
        ("h+i", "ሂ"),
        ("h+a", "ሃ"),
        ("h+e+e", "ሄ"),
        ("h", "ህ"),
        ("h+o", "ሆ"),
        ("h+u+a", "ኋ"),
    ]
    assert "h + e = ሀ" in get_try_it_hint(custom)
    assert get_v2_key_shortcuts(custom, "KEY_B", "B") == [
        "b+e",
        "b+u",
        "b+i",
        "b+a",
        "b+e+e",
        "b",
        "b+o",
    ]


def test_reset_vowel_keys_and_reset_all() -> None:
    layout = _load_default_layout()
    session = V2LayoutEditSession(layout)
    session.set_vowel_sequence(5, ["KEY_E", "KEY_E", "KEY_E"])
    assert session.is_dirty is True

    session.reset_vowel_keys()
    seqs = session.get_vowel_sequences()
    assert seqs[1] == ["KEY_E"]
    assert seqs[4] == ["KEY_A"]
    assert seqs[5] == ["KEY_E", "KEY_E"]

    session.set_vowel_sequence(5, ["KEY_E", "KEY_E", "KEY_E"])
    session.reset_all()
    assert get_vowel_sequences(session._current)[5] == ["KEY_E", "KEY_E"]


def test_fresh_config_restore_default_and_existing_layout_untouched(tmp_path) -> None:
    from geezkey.core.config_manager import ConfigManager
    from geezkey.core.layout_manager import migrate_to_vowel, restore_default_layout

    cm = ConfigManager(tmp_path / "fresh_cfg")
    cm.ensure_initialized()
    loaded, _ = cm.load_layout("default")
    assert loaded is not None

    eng = ComposeEngine(loaded)
    assert _type_keys(eng, ["KEY_H", "KEY_E"]) == "ሀ"
    eng.reset()
    assert _type_keys(eng, ["KEY_H", "KEY_U"]) == "ሁ"
    eng.reset()
    assert _type_keys(eng, ["KEY_H", "KEY_I"]) == "ሂ"
    eng.reset()
    assert _type_keys(eng, ["KEY_H", "KEY_A"]) == "ሃ"
    eng.reset()
    assert _type_keys(eng, ["KEY_H", "KEY_E", "KEY_E"]) == "ሄ"
    eng.reset()
    assert _type_keys(eng, ["KEY_H"]) == "ህ"
    eng.reset()
    assert _type_keys(eng, ["KEY_H", "KEY_O"]) == "ሆ"
    eng.reset()
    assert _type_keys(eng, ["KEY_S", "KEY_E", "KEY_L", "KEY_A", "KEY_M"]) == "ሰላም"

    # Restore Default and Reset all to default give the same table
    res_restore = restore_default_layout(cm)
    assert res_restore.ok is True, res_restore.message
    restored, _ = cm.load_layout("default")
    assert get_vowel_sequences(restored) == get_vowel_sequences(loaded)

    session = V2LayoutEditSession(loaded)
    session.set_vowel_sequence(7, ["KEY_O", "KEY_O"])
    session.reset_all()
    assert session.get_vowel_sequences() == get_vowel_sequences(loaded)

    # Existing user layout file is NOT changed on startup or upgrade
    custom_path = cm.layouts_dir / "custom_user.json"
    custom_data = copy.deepcopy(loaded)
    custom_data["name"] = "My Custom Layout"
    custom_data["vowel_sequences"]["1"] = ["KEY_A"]
    custom_data["vowel_sequences"]["4"] = ["KEY_A", "KEY_A"]
    custom_data["vowel_sequences"]["5"] = ["KEY_E"]
    custom_path.write_text(json.dumps(custom_data, ensure_ascii=False, indent=2), encoding="utf-8")
    before_bytes = custom_path.read_bytes()

    cm.ensure_initialized()
    migrate_to_vowel(cm)
    assert custom_path.read_bytes() == before_bytes


def test_guide_shows_shift_and_non_family_rules():
    layout = _load_default_layout()
    layout["typing_rules"] = {"Twa": "ጧ", "1": "፩", "ba": "ቧ"}
    shifted = dict(get_quick_guide_data(layout, "T"))
    assert shifted["T+u+a"] == shifted["T+w+a"] == "ጧ"
    assert get_quick_guide_data(layout, "1") == [("1", "፩")]
    assert dict(get_quick_guide_data(layout, "b"))["b+a"] == "ቧ"
