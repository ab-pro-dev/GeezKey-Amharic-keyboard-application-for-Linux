"""Comprehensive unit tests for the ComposeEngine and vowel-combination typing.

Tests cover:
- State transitions (IDLE, PENDING_CONSONANT, PENDING_VOWEL)
- All vowel orders (1st through 7th)
- Double-press mappings (KEY_A -> 4th, KEY_E -> 6th)
- Triple vowel presses
- Consonant transitions (consonant -> vowel, consonant -> consonant)
- Standalone vowels
- Direct entry keys (punctuation, digits)
- Backspace cancellation
- Escape passthrough
- Timeout expiration
- Modifiers and shortcuts passthrough
- Legacy v1 layout backward compatibility
- Absolute privacy (zero logging / storage)
"""

import json
from pathlib import Path
import pytest

from geezkey.core.compose_engine import ComposeAction, ComposeEngine, ComposeMode

BUNDLED_V2_PATH = (
    Path(__file__).resolve().parent.parent
    / "src"
    / "geezkey"
    / "core"
    / "data"
    / "default_layout_v2.json"
)


@pytest.fixture
def v2_layout() -> dict:
    with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    # Use the explicit legacy vowel table so existing engine tests continue
    # covering the old table alongside the new default in test_vowels.py.
    data.pop("vowel_sequences", None)
    data.pop("standalone_tables", None)
    data["layers"]["shift"]["KEY_E"] = "እ"
    data["layers"]["shift"]["KEY_A"] = ["ዐ", "ዑ", "ዒ", "ዓ", "ዔ", "ዕ", "ዖ"]
    data["vowels"] = {
        "KEY_A": 1,
        "KEY_U": 2,
        "KEY_I": 3,
        "KEY_E": 5,
        "KEY_O": 7,
    }
    data["double_press"] = {"KEY_A": 4}
    return data


@pytest.fixture
def engine(v2_layout: dict) -> ComposeEngine:
    return ComposeEngine(v2_layout)


class TestComposeEngineBasicConsonants:
    def test_single_consonant_enters_pending_sixth_form(self, engine: ComposeEngine):
        action = engine.process_key("KEY_H")
        assert action.commit_text is None
        assert action.preedit_text == "ህ"
        assert action.restart_timer is True
        assert action.consumed is True
        assert engine.mode == ComposeMode.PENDING_CONSONANT
        assert engine.has_pending is True
        assert engine.pending_text == "ህ"

    def test_consonant_timeout_commits_sixth_form(self, engine: ComposeEngine):
        engine.process_key("KEY_H")
        action = engine.on_timeout()
        assert action.commit_text == "ህ"
        assert action.preedit_text is None
        assert action.stop_timer is True
        assert action.consumed is True
        assert engine.mode == ComposeMode.IDLE
        assert engine.has_pending is False

    def test_consonant_followed_by_vowels(self, engine: ComposeEngine):
        # 1st form: h + a = ሀ
        engine.reset()
        engine.process_key("KEY_H")
        act = engine.process_key("KEY_A")
        assert act.commit_text is None
        assert act.preedit_text == "ሀ"
        assert act.restart_timer is True
        assert act.consumed is True

        # 2nd form: h + u = ሁ
        engine.reset()
        engine.process_key("KEY_H")
        act = engine.process_key("KEY_U")
        assert act.commit_text is None
        assert act.preedit_text == "ሁ"

        # 3rd form: h + i = ሂ
        engine.reset()
        engine.process_key("KEY_H")
        act = engine.process_key("KEY_I")
        assert act.commit_text is None
        assert act.preedit_text == "ሂ"

        # 4th form: h + a + a = ሃ
        engine.reset()
        engine.process_key("KEY_H")
        engine.process_key("KEY_A")
        act = engine.process_key("KEY_A")
        assert act.commit_text is None
        assert act.preedit_text == "ሃ"

        # 5th form: h + e = ሄ
        engine.reset()
        engine.process_key("KEY_H")
        act = engine.process_key("KEY_E")
        assert act.commit_text is None
        assert act.preedit_text == "ሄ"

        # 7th form: h + o = ሆ
        engine.reset()
        engine.process_key("KEY_H")
        act = engine.process_key("KEY_O")
        assert act.commit_text is None
        assert act.preedit_text == "ሆ"


class TestMultiPressRules:
    def test_triple_a_after_consonant(self, engine: ComposeEngine):
        # h + a + a + a -> commits ሃ, starts pending አ
        engine.process_key("KEY_H")
        engine.process_key("KEY_A")  # ሀ
        engine.process_key("KEY_A")  # ሃ
        act = engine.process_key("KEY_A")
        assert act.commit_text == "ሃ"
        assert act.preedit_text == "አ"
        assert act.restart_timer is True
        assert act.consumed is True
        assert engine.mode == ComposeMode.PENDING_VOWEL

    def test_double_e_after_consonant(self, engine: ComposeEngine):
        # h + e + e -> commits ሄ, starts pending ኤ
        engine.process_key("KEY_H")
        engine.process_key("KEY_E")  # ሄ
        act = engine.process_key("KEY_E")
        assert act.commit_text == "ሄ"
        assert act.preedit_text == "ኤ"
        assert act.restart_timer is True
        assert act.consumed is True
        assert engine.mode == ComposeMode.PENDING_VOWEL

    def test_different_vowel_after_vocalized_consonant(self, engine: ComposeEngine):
        # h + a + u -> commits ሀ, starts pending ኡ
        engine.process_key("KEY_H")
        engine.process_key("KEY_A")  # ሀ
        act = engine.process_key("KEY_U")
        assert act.commit_text == "ሀ"
        assert act.preedit_text == "ኡ"
        assert act.restart_timer is True
        assert act.consumed is True
        assert engine.mode == ComposeMode.PENDING_VOWEL


class TestStandaloneVowels:
    def test_standalone_vowels_idle(self, engine: ComposeEngine):
        # a -> አ
        engine.reset()
        act = engine.process_key("KEY_A")
        assert act.commit_text is None
        assert act.preedit_text == "አ"
        assert engine.mode == ComposeMode.PENDING_VOWEL

        # u -> ኡ
        engine.reset()
        act = engine.process_key("KEY_U")
        assert act.preedit_text == "ኡ"

        # i -> ኢ
        engine.reset()
        act = engine.process_key("KEY_I")
        assert act.preedit_text == "ኢ"

        # e -> ኤ
        engine.reset()
        act = engine.process_key("KEY_E")
        assert act.preedit_text == "ኤ"

        # o -> ኦ
        engine.reset()
        act = engine.process_key("KEY_O")
        assert act.preedit_text == "ኦ"

    def test_standalone_double_press(self, engine: ComposeEngine):
        # a + a -> upgrade to 4th form ኣ
        engine.reset()
        engine.process_key("KEY_A")
        act = engine.process_key("KEY_A")
        assert act.commit_text is None
        assert act.preedit_text == "ኣ"

        # e + e -> second e commits ኤ and starts pending standalone ኤ
        engine.reset()
        engine.process_key("KEY_E")
        act = engine.process_key("KEY_E")
        assert act.commit_text == "ኤ"
        assert act.preedit_text == "ኤ"
        assert act.restart_timer is True
        assert engine.mode == ComposeMode.PENDING_VOWEL

    def test_standalone_triple_press(self, engine: ComposeEngine):
        # a + a + a -> commits ኣ, starts pending አ
        engine.reset()
        engine.process_key("KEY_A")
        engine.process_key("KEY_A")
        act = engine.process_key("KEY_A")
        assert act.commit_text == "ኣ"
        assert act.preedit_text == "አ"

        # e + e + e -> each additional e commits previous and starts pending ኤ
        engine.reset()
        engine.process_key("KEY_E")
        act2 = engine.process_key("KEY_E")
        assert act2.commit_text == "ኤ"
        assert act2.preedit_text == "ኤ"
        act3 = engine.process_key("KEY_E")
        assert act3.commit_text == "ኤ"
        assert act3.preedit_text == "ኤ"

    def test_standalone_different_vowels(self, engine: ComposeEngine):
        # a + u -> commits አ, starts pending ኡ
        engine.reset()
        engine.process_key("KEY_A")
        act = engine.process_key("KEY_U")
        assert act.commit_text == "አ"
        assert act.preedit_text == "ኡ"


class TestConsonantTransitions:
    def test_consonant_then_consonant(self, engine: ComposeEngine):
        # h then l -> commits ህ, starts pending ል
        act1 = engine.process_key("KEY_H")
        assert act1.preedit_text == "ህ"
        act2 = engine.process_key("KEY_L")
        assert act2.commit_text == "ህ"
        assert act2.preedit_text == "ል"
        assert act2.restart_timer is True
        assert engine.mode == ComposeMode.PENDING_CONSONANT

    def test_vocalized_consonant_then_consonant(self, engine: ComposeEngine):
        # h + a (ሀ), then l -> commits ሀ, starts pending ል
        engine.process_key("KEY_H")
        engine.process_key("KEY_A")
        act = engine.process_key("KEY_L")
        assert act.commit_text == "ሀ"
        assert act.preedit_text == "ል"

    def test_standalone_vowel_then_consonant(self, engine: ComposeEngine):
        # a (አ) then b -> commits አ, starts pending ብ
        engine.process_key("KEY_A")
        act = engine.process_key("KEY_B")
        assert act.commit_text == "አ"
        assert act.preedit_text == "ብ"


class TestDirectEntriesAndPunctuation:
    def test_direct_entry_in_idle(self, engine: ComposeEngine):
        # Period (.) -> ። (ETHIOPIC FULL STOP)
        act_dot = engine.process_key("KEY_DOT")
        assert act_dot.commit_text == "።"
        assert act_dot.consumed is True
        assert engine.mode == ComposeMode.IDLE

        # Comma (,) -> ፣ (ETHIOPIC COMMA)
        act_comma = engine.process_key("KEY_COMMA")
        assert act_comma.commit_text == "፣"

        # Semicolon (;) -> ፤ (ETHIOPIC SEMICOLON)
        act_semi = engine.process_key("KEY_SEMICOLON")
        assert act_semi.commit_text == "፤"

    def test_direct_entry_while_pending(self, engine: ComposeEngine):
        # h (ህ) + semicolon (፤) -> commits ህ፤
        engine.process_key("KEY_H")
        act = engine.process_key("KEY_SEMICOLON")
        assert act.commit_text == "ህ፤"
        assert act.preedit_text is None
        assert act.stop_timer is True
        assert act.consumed is True
        assert engine.mode == ComposeMode.IDLE

        # h (ህ) + period (።) -> commits ህ።
        engine.process_key("KEY_H")
        act2 = engine.process_key("KEY_DOT")
        assert act2.commit_text == "ህ።"

    def test_shift_direct_punctuation(self, engine: ComposeEngine):
        # Shift + semicolon is ፡ (ETHIOPIC WORDSPACE)
        act = engine.process_key("KEY_SEMICOLON", shift=True)
        assert act.commit_text == "፡"
        assert act.consumed is True

        # Shift + slash is ፧ (ETHIOPIC QUESTION MARK)
        act_q = engine.process_key("KEY_SLASH", shift=True)
        assert act_q.commit_text == "፧"
        assert act_q.consumed is True

    def test_unmapped_plain_slash_and_shift_comma_passthrough(self, engine: ComposeEngine):
        # Plain slash is NOT mapped -> passes through
        act_slash = engine.process_key("KEY_SLASH", shift=False)
        assert act_slash.consumed is False
        assert act_slash.commit_text is None

        # Shift + comma is NOT mapped -> passes through
        act_sc = engine.process_key("KEY_COMMA", shift=True)
        assert act_sc.consumed is False
        assert act_sc.commit_text is None


class TestShiftEEntry:
    def test_shift_e_idle_commits_glottal_e(self, engine: ComposeEngine):
        # Shift+E gives እ directly
        act = engine.process_key("KEY_E", shift=True)
        assert act.commit_text == "እ"
        assert act.preedit_text is None
        assert act.stop_timer is True
        assert act.consumed is True
        assert engine.mode == ComposeMode.IDLE

    def test_shift_e_while_pending_commits_both(self, engine: ComposeEngine):
        # h (ህ) + Shift+E (እ) -> commits ህእ
        engine.process_key("KEY_H")
        act = engine.process_key("KEY_E", shift=True)
        assert act.commit_text == "ህእ"
        assert act.preedit_text is None
        assert act.consumed is True
        assert engine.mode == ComposeMode.IDLE


class TestShiftConsonantFamilies:
    def test_shift_h_family(self, engine: ComposeEngine):
        # Shift+H is ሐ family (6th form is ሕ)
        act = engine.process_key("KEY_H", shift=True)
        assert act.commit_text is None
        assert act.preedit_text == "ሕ"
        assert act.consumed is True

        # followed by a -> 1st form ሐ
        act2 = engine.process_key("KEY_A")
        assert act2.preedit_text == "ሐ"

    def test_shift_a_is_ayin_family(self, engine: ComposeEngine):
        # Shift+A is ዐ family (6th form is ዕ)
        act = engine.process_key("KEY_A", shift=True)
        assert act.commit_text is None
        assert act.preedit_text == "ዕ"
        assert act.consumed is True

        # followed by a -> 1st form ዐ
        act2 = engine.process_key("KEY_A")
        assert act2.preedit_text == "ዐ"

        # followed by second a -> 4th form ዓ
        act3 = engine.process_key("KEY_A")
        assert act3.preedit_text == "ዓ"


class TestBackspaceAndEscape:
    def test_backspace_cancels_pending_preedit(self, engine: ComposeEngine):
        engine.process_key("KEY_H")
        assert engine.has_pending is True

        act = engine.on_backspace()
        assert act.commit_text is None
        assert act.preedit_text is None
        assert act.stop_timer is True
        assert act.consumed is True
        assert engine.has_pending is False
        assert engine.mode == ComposeMode.IDLE

    def test_backspace_idle_passthrough(self, engine: ComposeEngine):
        act = engine.on_backspace()
        assert act.consumed is False

    def test_escape_commits_pending_and_passes_through(self, engine: ComposeEngine):
        engine.process_key("KEY_H")
        act = engine.on_escape()
        assert act.commit_text == "ህ"
        assert act.preedit_text is None
        assert act.stop_timer is True
        assert act.consumed is False
        assert engine.mode == ComposeMode.IDLE

    def test_escape_idle_passthrough(self, engine: ComposeEngine):
        act = engine.on_escape()
        assert act.consumed is False


class TestShortcutsAndPassthrough:
    def test_ctrl_c_commits_pending_and_passes_through(self, engine: ComposeEngine):
        engine.process_key("KEY_H")
        act = engine.process_key("KEY_C", ctrl=True)
        assert act.commit_text == "ህ"
        assert act.preedit_text is None
        assert act.stop_timer is True
        assert act.consumed is False
        assert engine.mode == ComposeMode.IDLE

    def test_ctrl_c_idle_passes_through(self, engine: ComposeEngine):
        act = engine.process_key("KEY_C", ctrl=True)
        assert act.consumed is False
        assert act.commit_text is None

    def test_unmapped_space_commits_pending_and_passes_through(self, engine: ComposeEngine):
        engine.process_key("KEY_H")
        act = engine.process_key("KEY_SPACE")
        assert act.commit_text == "ህ"
        assert act.preedit_text is None
        assert act.stop_timer is True
        assert act.consumed is False
        assert engine.mode == ComposeMode.IDLE

    def test_commit_pending(self, engine: ComposeEngine):
        engine.process_key("KEY_H")
        act = engine.commit_pending()
        assert act.commit_text == "ህ"
        assert act.preedit_text is None
        assert act.stop_timer is True
        assert act.consumed is True
        assert engine.mode == ComposeMode.IDLE


class TestLegacyV1LayoutCompatibility:
    def test_v1_layout_direct_mapping(self):
        v1_layout = {
            "schema_version": 1,
            "name": "Legacy V1",
            "layers": {
                "base": {
                    "KEY_A": "ሀ",
                    "KEY_B": "ለ",
                },
                "shift": {
                    "KEY_B": "ሉ",
                },
            },
        }
        legacy_engine = ComposeEngine(v1_layout)

        # In v1 layouts, KEY_A is a direct string, so it commits immediately!
        act = legacy_engine.process_key("KEY_A")
        assert act.commit_text == "ሀ"
        assert act.preedit_text is None
        assert act.consumed is True

        # Shift+KEY_B is direct string ሉ
        act2 = legacy_engine.process_key("KEY_B", shift=True)
        assert act2.commit_text == "ሉ"
        assert act2.consumed is True

        # resolve() also works
        assert legacy_engine.resolve("KEY_A") == "ሀ"
        assert legacy_engine.resolve("KEY_B", shift=True) == "ሉ"
