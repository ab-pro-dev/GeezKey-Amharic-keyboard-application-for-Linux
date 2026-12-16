#!/usr/bin/env python3
"""Smoke test and verification proof for labialized shortcut chords (step L2b).

Simulates all 25 default shortcuts through the engine code and prints:
  character | shortcut | committed char | PASS/FAIL
Followed by "25/25 PASS".
Also tests and prints the results of the two custom-chord cases:
  1. A layout with {"ctrl+shift+KEY_L": "ል"} -> Ctrl+Shift+L gives ል, Ctrl+Shift+T passes through
  2. A custom layout with another family on L -> default result changes to matching labialized letter
Exits with 1 on any failure.
"""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import sys
import tempfile

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

import gi

gi.require_version("IBus", "1.0")
from gi.repository import IBus

from geezkey.core.config_manager import ConfigManager
from geezkey.core.labialized import format_chord_display
from geezkey.core.layout_v2 import BUNDLED_V2_PATH
import geezkey.ibus.engine as engine_mod
from geezkey.ibus.engine import KEYCODE_TO_KEY, GeezKeyEngine

engine_mod.log = lambda msg: None

KEY_TO_KEYCODE: dict[str, int] = {v: k for k, v in KEYCODE_TO_KEY.items()}

# 25 unique labialized characters in the default layout
DEFAULT_SHORTCUTS = [
    # 18 Ctrl+Shift chords (Normal/base layer)
    ("ኋ", "ctrl+shift+KEY_H", False),
    ("ሏ", "ctrl+shift+KEY_L", False),
    ("ሟ", "ctrl+shift+KEY_M", False),
    ("ሯ", "ctrl+shift+KEY_R", False),
    ("ሷ", "ctrl+shift+KEY_S", False),
    ("ቋ", "ctrl+shift+KEY_Q", False),
    ("ቧ", "ctrl+shift+KEY_B", False),
    ("ቯ", "ctrl+shift+KEY_V", False),
    ("ቷ", "ctrl+shift+KEY_T", False),
    ("ቿ", "ctrl+shift+KEY_C", False),
    ("ኗ", "ctrl+shift+KEY_N", False),
    ("ኳ", "ctrl+shift+KEY_K", False),
    ("ዟ", "ctrl+shift+KEY_Z", False),
    ("ዷ", "ctrl+shift+KEY_D", False),
    ("ጇ", "ctrl+shift+KEY_J", False),
    ("ጓ", "ctrl+shift+KEY_G", False),
    ("ፏ", "ctrl+shift+KEY_F", False),
    ("ፗ", "ctrl+shift+KEY_P", False),
    # 7 Ctrl+Shift+Alt chords (Shift layer)
    ("ሿ", "ctrl+shift+alt+KEY_S", True),
    ("ጧ", "ctrl+shift+alt+KEY_T", True),
    ("ጯ", "ctrl+shift+alt+KEY_C", True),
    ("ኟ", "ctrl+shift+alt+KEY_N", True),
    ("ዃ", "ctrl+shift+alt+KEY_K", True),
    ("ዧ", "ctrl+shift+alt+KEY_Z", True),
    ("ጷ", "ctrl+shift+alt+KEY_P", True),
]


def simulate_engine_key(engine: GeezKeyEngine, keycode: int, state: int) -> tuple[bool, str]:
    committed: list[str] = []

    def mock_commit(text):
        if hasattr(text, "get_text"):
            committed.append(text.get_text())
        else:
            committed.append(str(text))

    engine.commit_text = mock_commit
    consumed = engine.do_process_key_event(0, keycode, state)
    committed_str = "".join(committed)
    return consumed, committed_str


def run_smoke_test() -> int:
    tmp_dir = Path(tempfile.mkdtemp(prefix="geezkey_smoke_"))
    failures = 0
    try:
        # Part 1: All 25 default shortcuts
        print("=" * 70)
        print("GEEZKEY LABIALIZED SHORTCUTS PROOF (DEFAULT LAYOUT)")
        print("=" * 70)
        print(f"{'Character':<10} | {'Shortcut':<24} | {'Committed Char':<16} | {'Status'}")
        print("-" * 70)

        engine = GeezKeyEngine(config_dir=tmp_dir)

        pass_count = 0
        for expected_char, chord_str, is_alt in DEFAULT_SHORTCUTS:
            # Extract KEY_X
            key_name = chord_str.split("+")[-1]
            keycode = KEY_TO_KEYCODE.get(key_name)
            if keycode is None:
                print(f"Error: keycode not found for {key_name}", file=sys.stderr)
                failures += 1
                continue

            # State: Ctrl (0x4) + Shift (0x1) = 0x5; plus Alt (0x8) = 0xD
            state = 0xD if is_alt else 0x5
            display_shortcut = format_chord_display(chord_str)

            consumed, committed_char = simulate_engine_key(engine, keycode, state)
            status = "PASS" if (consumed and committed_char == expected_char) else "FAIL"

            if status == "PASS":
                pass_count += 1
            else:
                failures += 1

            print(f"{expected_char:<10} | {display_shortcut:<24} | {committed_char:<16} | {status}")

        print("-" * 70)
        summary_line = f"{pass_count}/25 PASS"
        print(summary_line)
        print("=" * 70)
        print()

        # Part 2: Custom chord layout
        print("=" * 70)
        print("CUSTOM CHORD CASES")
        print("=" * 70)

        # Case 1: layout with {"ctrl+shift+KEY_L": "ል"}
        cm1 = ConfigManager(tmp_dir / "custom1")
        cm1.ensure_initialized()
        with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
            layout1 = json.load(f)
        layout1["name"] = "Custom L to ል"
        layout1["chords"] = {"ctrl+shift+KEY_L": "ል"}
        cm1.save_layout("custom1", layout1)
        with open(cm1.config_file, "w", encoding="utf-8") as f:
            json.dump({"current_layout": "custom1"}, f)

        engine1 = GeezKeyEngine(config_dir=cm1.config_dir)

        # Ctrl+Shift+L -> ል
        c1, val1 = simulate_engine_key(engine1, KEY_TO_KEYCODE["KEY_L"], 0x5)
        st1 = "PASS" if (c1 and val1 == "ል") else "FAIL"
        if st1 == "FAIL":
            failures += 1
        print(f"Case 1a: Custom chord Ctrl+Shift+L -> '{val1}' (expected 'ል'): {st1}")

        # Ctrl+Shift+T -> passthrough (not consumed, committed empty)
        c2, val2 = simulate_engine_key(engine1, KEY_TO_KEYCODE["KEY_T"], 0x5)
        st2 = "PASS" if (not c2 and val2 == "") else "FAIL"
        if st2 == "FAIL":
            failures += 1
        print(f"Case 1b: Unassigned Ctrl+Shift+T -> passthrough (consumed={c2}): {st2}")

        # Case 2: Custom layout with another family on L (መ on L -> ሟ)
        cm2 = ConfigManager(tmp_dir / "custom2")
        cm2.ensure_initialized()
        with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
            layout2 = json.load(f)
        layout2["name"] = "M on L"
        layout2["layers"]["base"]["KEY_L"] = ["መ", "ሙ", "ሚ", "ማ", "ሜ", "ም", "ሞ"]
        cm2.save_layout("custom2", layout2)
        with open(cm2.config_file, "w", encoding="utf-8") as f:
            json.dump({"current_layout": "custom2"}, f)

        engine2 = GeezKeyEngine(config_dir=cm2.config_dir)

        # Ctrl+Shift+L -> ሟ
        c3, val3 = simulate_engine_key(engine2, KEY_TO_KEYCODE["KEY_L"], 0x5)
        st3 = "PASS" if (c3 and val3 == "ሟ") else "FAIL"
        if st3 == "FAIL":
            failures += 1
        print(f"Case 2: Custom family (መ on KEY_L) Ctrl+Shift+L -> '{val3}' (expected 'ሟ'): {st3}")
        print("=" * 70)

    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    if failures > 0:
        print(f"\nFAILURE: {failures} test(s) failed.", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(run_smoke_test())
