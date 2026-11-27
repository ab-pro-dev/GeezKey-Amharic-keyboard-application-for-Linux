#!/usr/bin/env python3
"""Proof script for customizable letter shortcuts (step L2c).

Demonstrates cases a through i as required by the specification.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
import sys
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from geezkey.core.chords import (
    check_language_switch_conflict,
    find_conflict,
    remove_chord,
    reset_chords,
    set_chord,
    validate_chord,
    validate_value,
)
from geezkey.core.labialized import effective_chords, format_chord_display
from geezkey.core.layout_v2 import BUNDLED_V2_PATH


def main() -> int:
    with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
        base_layout = json.load(f)

    print("=" * 80)
    print("GEEZKEY STEP L2c: LETTER SHORTCUT CHORDS PROOF (CASES a - i)")
    print("=" * 80)

    # a. layout with no chords field: effective table has the defaults.
    layout = copy.deepcopy(base_layout)
    layout.pop("chords", None)
    eff_a = effective_chords(layout)
    has_chords_a = "chords" in layout
    h_val_a = eff_a.get("ctrl+shift+KEY_H")
    l_val_a = eff_a.get("ctrl+shift+KEY_L")
    ok_a = (not has_chords_a) and (len(eff_a) == 26) and (h_val_a == "ኋ") and (l_val_a == "ሏ")
    print("\nCase a: Layout with no chords field (defaults)")
    print(f"  • 'chords' in layout: {has_chords_a}")
    print(f"  • Total effective chords: {len(eff_a)}")
    print(f"  • Sample chords: Ctrl+Shift+H -> {h_val_a}, Ctrl+Shift+L -> {l_val_a}")
    print(f"  • Result: {'PASS' if ok_a else 'FAIL'}")

    # b. set_chord adds an override: chords field now exists; other defaults remain in effective table.
    # We add an override for an unassigned key (e.g. KEY_Y -> ኘ)
    ok_b_res, msg_b = set_chord(layout, "ctrl+shift+KEY_Y", "ኘ")
    eff_b = effective_chords(layout)
    has_chords_b = "chords" in layout
    y_val_b = eff_b.get("ctrl+shift+KEY_Y")
    h_val_b = eff_b.get("ctrl+shift+KEY_H")
    l_val_b = eff_b.get("ctrl+shift+KEY_L")
    ok_b = (
        ok_b_res
        and has_chords_b
        and (y_val_b == "ኘ")
        and (h_val_b == "ኋ")
        and (l_val_b == "ሏ")
        and (len(eff_b) == 27)
    )
    print("\nCase b: set_chord adds an override (first edit writes full effective table)")
    print(f"  • 'chords' field created: {has_chords_b} (count: {len(layout.get('chords', {}))})")
    print(f"  • Target chord: Ctrl+Shift+Y -> {y_val_b}")
    print(f"  • Other defaults retained: Ctrl+Shift+H -> {h_val_b}, Ctrl+Shift+L -> {l_val_b}")
    print(f"  • Result: {'PASS' if ok_b else 'FAIL'}")

    # c. set_chord without replace on an existing chord fails.
    ok_c_res, msg_c = set_chord(layout, "ctrl+shift+KEY_H", "XYZ", replace=False)
    eff_c = effective_chords(layout)
    h_val_c = eff_c.get("ctrl+shift+KEY_H")
    ok_c = (not ok_c_res) and (h_val_c == "ኋ")
    print("\nCase c: set_chord without replace on existing chord fails")
    print(f"  • Call return: ok={ok_c_res}, message='{msg_c}'")
    print(f"  • Existing value untouched: Ctrl+Shift+H -> {h_val_c}")
    print(f"  • Result: {'PASS' if ok_c else 'FAIL'}")

    # d. set_chord with replace=True overwrites.
    ok_d_res, msg_d = set_chord(layout, "ctrl+shift+KEY_H", "XYZ", replace=True)
    eff_d = effective_chords(layout)
    h_val_d = eff_d.get("ctrl+shift+KEY_H")
    l_val_d = eff_d.get("ctrl+shift+KEY_L")
    ok_d = ok_d_res and (h_val_d == "XYZ") and (l_val_d == "ሏ")
    print("\nCase d: set_chord with replace=True overwrites")
    print(f"  • Call return: ok={ok_d_res}, message='{msg_d}'")
    print(f"  • Updated value: Ctrl+Shift+H -> {h_val_d}")
    print(f"  • Other defaults intact: Ctrl+Shift+L -> {l_val_d}")
    print(f"  • Result: {'PASS' if ok_d else 'FAIL'}")

    # e. chord matching the language switch shortcut is rejected.
    with patch("geezkey.services.shortcut_service.get_current_bindings") as mock_bindings:
        mock_bindings.return_value = {
            ("org.gnome.desktop.wm.keybindings", "switch-input-source"): ["<Control><Shift>k"]
        }
        ok_e_res, msg_e = set_chord(layout, "ctrl+shift+KEY_K", "ኳ", replace=True)
        ok_e = (not ok_e_res) and ("conflicts with the desktop language-switch shortcut" in msg_e)
    print("\nCase e: chord matching language switch shortcut is rejected")
    print(f"  • Configured desktop switch: <Control><Shift>k")
    print(f"  • Rejection message: '{msg_e}'")
    print(f"  • Result: {'PASS' if ok_e else 'FAIL'}")

    # f. chord on a modifier key is rejected.
    ok_f_res, msg_f = set_chord(layout, "ctrl+shift+KEY_LEFTSHIFT", "ሀ", replace=True)
    ok_f = (not ok_f_res) and ("Modifier keys cannot be used" in msg_f)
    print("\nCase f: chord on a modifier key is rejected")
    print(f"  • Attempted chord: ctrl+shift+KEY_LEFTSHIFT")
    print(f"  • Rejection message: '{msg_f}'")
    print(f"  • Result: {'PASS' if ok_f else 'FAIL'}")

    # g. remove_chord removes one: others remain.
    ok_g_res, msg_g = remove_chord(layout, "ctrl+shift+KEY_H")
    eff_g = effective_chords(layout)
    h_in_eff_g = "ctrl+shift+KEY_H" in eff_g
    l_val_g = eff_g.get("ctrl+shift+KEY_L")
    ok_g = ok_g_res and (not h_in_eff_g) and (l_val_g == "ሏ")
    print("\nCase g: remove_chord removes one, others remain")
    print(f"  • Removed: ctrl+shift+KEY_H ('{msg_g}')")
    print(f"  • In effective chords: {h_in_eff_g}")
    print(f"  • Retained chords: Ctrl+Shift+L -> {l_val_g}")
    print(f"  • Result: {'PASS' if ok_g else 'FAIL'}")

    # h. remove_chord removing the last entry leaves "chords": {}.
    test_h_layout = {
        "schema_version": 2,
        "name": "Single Chord Layout",
        "layers": {"base": {"KEY_A": ["አ"]}},
        "chords": {"ctrl+shift+KEY_A": "አ"},
    }
    ok_h_res, msg_h = remove_chord(test_h_layout, "ctrl+shift+KEY_A")
    has_chords_h = "chords" in test_h_layout
    chords_val_h = test_h_layout.get("chords")
    eff_h = effective_chords(test_h_layout)
    ok_h = ok_h_res and has_chords_h and (chords_val_h == {}) and (eff_h == {})
    print("\nCase h: remove_chord on last entry leaves 'chords': {}")
    print(f"  • 'chords' key present in layout: {has_chords_h}")
    print(f"  • layout['chords'] value: {chords_val_h}")
    print(f"  • effective_chords(): {eff_h}")
    print(f"  • Result: {'PASS' if ok_h else 'FAIL'}")

    # i. reset_chords removes the "chords" field completely: defaults return.
    ok_i_res, msg_i = reset_chords(layout)
    has_chords_i = "chords" in layout
    eff_i = effective_chords(layout)
    h_val_i = eff_i.get("ctrl+shift+KEY_H")
    l_val_i = eff_i.get("ctrl+shift+KEY_L")
    ok_i = ok_i_res and (not has_chords_i) and (len(eff_i) == 26) and (h_val_i == "ኋ") and (l_val_i == "ሏ")
    print("\nCase i: reset_chords removes 'chords' field completely (defaults return)")
    print(f"  • reset_chords call: '{msg_i}'")
    print(f"  • 'chords' in layout: {has_chords_i}")
    print(f"  • Total effective chords: {len(eff_i)}")
    print(f"  • Restored defaults: Ctrl+Shift+H -> {h_val_i}, Ctrl+Shift+L -> {l_val_i}")
    print(f"  • Result: {'PASS' if ok_i else 'FAIL'}")

    print("\n" + "=" * 80)
    all_ok = all([ok_a, ok_b, ok_c, ok_d, ok_e, ok_f, ok_g, ok_h, ok_i])
    for tag, passed in [
        ("Case a (defaults when no chords field)", ok_a),
        ("Case b (set_chord full table copy + override)", ok_b),
        ("Case c (refuse existing without replace)", ok_c),
        ("Case d (replace=True overwrites)", ok_d),
        ("Case e (reject language switch match)", ok_e),
        ("Case f (reject modifier key chords)", ok_f),
        ("Case g (remove one, others remain)", ok_g),
        ("Case h (remove last leaves empty dict)", ok_h),
        ("Case i (reset_chords restores defaults)", ok_i),
    ]:
        print(f"smoke_chords: {tag:<48} {'PASS' if passed else 'FAIL'}")
    print("=" * 80)

    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
