"""Portable regression tests for the per-layout typing rules."""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from geezkey.core.compose_engine import ComposeEngine
from geezkey.core.config_manager import ConfigManager
from geezkey.core.layout_v2 import validate_layout_v2
from geezkey.core.typing_rules import EVENTS, overlaps
from geezkey.core.v2_editor import V2LayoutEditSession, load_bundled_v2_default


def compose(layout, text):
    engine = ComposeEngine(layout)
    output = ""
    for symbol in text:
        action = engine.process_key(*EVENTS[symbol])
        output += action.commit_text or ""
        if not action.consumed:
            output += symbol
    return output + (engine.commit_pending().commit_text or "")


class TypingRulesTest(TestCase):
    def setUp(self):
        self.layout = load_bundled_v2_default()
        self.session = V2LayoutEditSession(self.layout)

    def test_defaults_and_aliases(self):
        self.layout["typing_rules"] = {"bwa": "ቧ", "buu": "ቧ", "Lwa": "ሏ"}
        for spelling in ("bua", "bwa", "buu"):
            self.assertEqual(compose(self.layout, spelling), "ቧ")
        self.assertEqual(compose(self.layout, "bualuabwabuubwabwa"), "ቧሏቧቧቧቧ")
        self.assertEqual(compose(self.layout, "Lwa"), "ሏ")
        self.assertEqual(compose(self.layout, "lwa"), "ልዋ")
        self.assertEqual(compose(self.layout, "bu'a"), "ቡኣ")

    def test_shadow_one_form_only(self):
        self.layout["typing_rules"] = {"b": "ስ", "bi": "ሊ", "bua": "ሏ", "ch": "ጸ"}
        for text, expected in (("b", "ስ"), ("bi", "ሊ"), ("bua", "ሏ"), ("bu", "ቡ"),
                               ("ba", "ባ"), ("bee", "ቤ"), ("ch", "ጸ"), ("cha", "ቻ")):
            with self.subTest(text=text):
                self.assertEqual(compose(self.layout, text), expected)

    def test_replay_and_prefixes(self):
        self.layout["typing_rules"] = {"hh": "ሐ", "hha": "ሓ", "hhaa": "ሔ", "sz": "ሠ"}
        self.assertEqual(compose(self.layout, "hh"), "ሐ")
        self.assertEqual(compose(self.layout, "hha"), "ሓ")
        self.assertEqual(compose(self.layout, "hhaasz"), "ሔሠ")
        self.assertEqual(compose(self.layout, "hhselam"), "ሐሰላም")
        self.assertEqual(compose(self.layout, "hh'a"), "ሐኣ")
        self.assertEqual(overlaps("hha", self.layout["typing_rules"]), ["hh", "hhaa"])

    def test_unmatched_prefixes_do_not_lose_input(self):
        modified = {**self.layout, "typing_rules": {"selamx": "ሀ", "buaxx": "ሠ", "zZx": "ሓ"}}
        for text in ("selam", "selamat", "se", "bua", "bu'a", "bualua", "zZr", "selam."):
            self.assertEqual(compose(modified, text), compose(self.layout, text))

    def test_digits_punctuation_and_shift(self):
        self.layout["typing_rules"] = {"1": "፩", ".": "።", "!": "፨", "Sx": "ሸ"}
        self.assertEqual(compose(self.layout, "1.!Sx"), "፩።፨ሸ")

    def test_timeout_cancel_modifier_and_reset(self):
        self.layout["typing_rules"] = {"ss": "ሠ", "ssa": "ሣ"}
        engine = ComposeEngine(self.layout)
        for finish in (engine.on_timeout, engine.on_escape, engine.commit_pending):
            engine.process_key("KEY_S")
            self.assertEqual(engine.process_key("KEY_S").preedit_text, "ሠ")
            self.assertEqual(finish().commit_text, "ሠ")
            self.assertFalse(engine.has_pending)
        engine.process_key("KEY_S")
        self.assertTrue(engine.on_backspace().consumed)
        self.assertIsNone(engine.on_timeout().commit_text)
        engine.process_key("KEY_S")
        action = engine.process_key("KEY_Q", ctrl=True)
        self.assertEqual(action.commit_text, "ስ")
        self.assertFalse(action.consumed)
        engine.process_key("KEY_S")
        engine.reset()
        self.assertFalse(engine.has_pending)

    def test_validation(self):
        for invalid in (None, [], {"": "ቧ"}, {"x" * 9: "ቧ"}, {"a b": "ቧ"}, {"m'": "ሟ"},
                        {"ሰ": "ቧ"}, {"ss": "  "}, {"ss": "ሰላ"}, {"ss": 1}, {"ss": "\0"}):
            self.assertFalse(validate_layout_v2({**self.layout, "typing_rules": invalid}).ok)

    def test_editor_conflicts_rename_and_undo(self):
        session = self.session
        self.assertTrue(session.set_typing_rule("ss", "ሠ")[0])
        self.assertTrue(session.set_typing_rule("sz", "ሠ")[0])
        self.assertFalse(session.set_typing_rule("ss", "ሁ", "sz")[0])
        self.assertFalse(session.set_typing_rule("x", "ሁሂ", "sz")[0])
        self.assertEqual(session.get_typing_rules(), {"ss": "ሠ", "sz": "ሠ"})
        self.assertTrue(session.set_typing_rule("sZ", "ሠ", "sz")[0])
        session.remove_typing_rule("ss")
        self.assertEqual(session.get_typing_rules(), {"sZ": "ሠ"})
        session.discard_changes()
        self.assertFalse(session.is_dirty)
        self.assertNotIn("typing_rules", session.to_layout_dict())

    def test_conflicting_break_key(self):
        self.assertTrue(self.session.set_typing_rule("/q", "ቋ")[0])
        self.assertFalse(self.session.set_break_key("KEY_SLASH")[0])
        self.assertEqual(self.session.get_break_key(), "KEY_APOSTROPHE")

    def test_legacy_layout_round_trip(self):
        self.layout["chords"] = {"ctrl+shift+KEY_B": "ሏ"}
        self.layout["layers"]["base"]["KEY_B"].append("ቧ")
        session = V2LayoutEditSession(self.layout)
        self.assertTrue(session.set_typing_rule("bwa", "ቧ")[0])
        with TemporaryDirectory() as directory:
            cm = ConfigManager(Path(directory))
            cm.ensure_initialized()
            self.assertTrue(cm.save_layout("custom", session.to_layout_dict()).ok)
            saved, result = cm.load_layout("custom")
        self.assertTrue(result.ok)
        self.assertEqual(saved["chords"], self.layout["chords"])
        self.assertEqual(saved["layers"], self.layout["layers"])
        self.assertEqual(compose(saved, "bwabua"), "ቧቧ")
        session.reset_all()
        self.assertEqual(session.get_typing_rules(), {})


if __name__ == "__main__":
    import unittest
    unittest.main()
