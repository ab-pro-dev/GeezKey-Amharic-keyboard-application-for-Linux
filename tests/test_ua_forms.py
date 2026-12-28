"""Natural ua typing, custom layouts and compatibility with seven-form families."""

import json

import pytest

from geezkey.core.compose_engine import ComposeEngine
from geezkey.core.labialized import BASE_TO_LABIALIZED
from geezkey.core.v2_editor import V2LayoutEditSession, load_bundled_v2_default


def type_text(layout, text):
    engine = ComposeEngine(layout)
    output = []
    for letter in text:
        key = "KEY_APOSTROPHE" if letter == "'" else "KEY_" + letter.upper()
        action = engine.process_key(key, shift=letter.isupper())
        assert action.consumed
        output.append(action.commit_text or "")
    return "".join(output) + (engine.commit_pending().commit_text or "")


@pytest.mark.parametrize("text, expected", [
    ("bua", "ቧ"), ("lua", "ሏ"), ("mua", "ሟ"), ("kua", "ኳ"), ("qua", "ቋ"),
    ("gua", "ጓ"), ("Tua", "ጧ"), ("Sua", "ሿ"), ("chua", "ቿ"), ("tsua", "ፁኣ"),
    ("bualua", "ቧሏ"), ("bu'a", "ቡኣ"), ("wua", "ዉኣ"), ("ua", "ኡኣ"),
    ("bu", "ቡ"), ("ba", "ባ"), ("selam", "ሰላም"),
])
def test_default_combinations(text, expected):
    assert type_text(load_bundled_v2_default(), text) == expected


def test_all_legacy_families_support_ua():
    layout = load_bundled_v2_default()
    for base, expected in BASE_TO_LABIALIZED.items():
        layout["layers"]["base"]["KEY_B"][0] = base
        assert type_text(layout, "bua") == expected


def test_preedit_timeout_and_cancellation():
    engine = ComposeEngine(load_bundled_v2_default())
    for key, glyph in zip("BUA", "ብቡቧ"):
        action = engine.process_key("KEY_" + key)
        assert action.preedit_text == glyph
        assert not action.commit_text
    assert engine.on_timeout().commit_text == "ቧ"
    assert not engine.has_pending
    for key in "BUA":
        engine.process_key("KEY_" + key)
    assert engine.on_backspace().consumed
    assert not engine.commit_pending().commit_text


def test_preserve_custom_ua_after_edit_save_reload_and_reset():
    layout = load_bundled_v2_default()
    session = V2LayoutEditSession(layout)
    assert session.set_form("base", "KEY_B", 8, "ሏ")[0]
    assert session.set_form("shift", "KEY_T", 8, "ሟ")[0]
    assert session.set_form("base", "KEY_W", 8, "ዋ")[0]
    assert session.set_form("base", "KEY_B", 3, "ሊ")[0]
    saved = json.loads(json.dumps(session.to_layout_dict()))
    restored = V2LayoutEditSession(saved)
    assert restored.get_entry("base", "KEY_B") == list("በቡሊባቤብቦሏ")
    assert type_text(restored.to_layout_dict(), "buaTuawua") == "ሏሟዋ"
    assert restored.reset_key("base", "KEY_B")[0]
    assert type_text(restored.to_layout_dict(), "bua") == "ቧ"


def test_first_form_edit_keeps_ua():
    session = V2LayoutEditSession(load_bundled_v2_default())
    assert session.set_form("base", "KEY_B", 1, "ለ")[0]
    assert type_text(session.to_layout_dict(), "bebua") == "ለቧ"


def test_existing_custom_vowels_take_precedence():
    layout = load_bundled_v2_default()
    layout["vowel_sequences"]["5"] = ["KEY_U", "KEY_A"]
    assert type_text(layout, "bua") == "ቤ"
    layout["vowel_sequences"]["5"].append("KEY_E")
    assert type_text(layout, "buae") == "ቤ"
    layout["vowel_sequences"]["5"] = ["KEY_E", "KEY_E"]
    layout["vowel_sequences"]["4"] = ["KEY_A", "KEY_A"]
    assert type_text(layout, "bua") == "ቡኣ"
