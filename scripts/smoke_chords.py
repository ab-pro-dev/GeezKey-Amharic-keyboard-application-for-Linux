#!/usr/bin/env python3
"""Proof script for customizable letter shortcuts and dialog view-model (steps L2c/L2d)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from geezkey.core.chords import (
    ChordEditorViewModel,
    remove_chord,
    reset_chords,
    set_chord,
)
from geezkey.core.labialized import effective_chords
from geezkey.core.layout_v2 import BUNDLED_V2_PATH


def main() -> int:
    with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
        base_layout = json.load(f)

    print("=" * 80)
    print("GEEZKEY STEP L2d: LETTER SHORTCUT CHORDS & DIALOG PROOF")
    print("=" * 80)

    # a. layout with no chords field: effective table has the defaults.
    layout = copy.deepcopy(base_layout)
    layout.pop("chords", None)
    eff_a = effective_chords(layout)
    ok_a = (
        ("chords" not in layout)
        and (len(eff_a) == 26)
        and (eff_a.get("ctrl+shift+KEY_H") == "ኋ")
        and (eff_a.get("ctrl+shift+KEY_L") == "ሏ")
    )
    print("\nCase a: Layout with no chords field (defaults)")
    print(f"  • 'chords' in layout: {'chords' in layout}")
    print(f"  • Total effective chords: {len(eff_a)}")
    print(f"  • Result: {'PASS' if ok_a else 'FAIL'}")

    # b. set_chord adds an override: chords field now exists; other defaults remain.
    ok_b_res, _ = set_chord(layout, "ctrl+shift+KEY_Y", "ኘ")
    eff_b = effective_chords(layout)
    ok_b = (
        ok_b_res
        and ("chords" in layout)
        and (eff_b.get("ctrl+shift+KEY_Y") == "ኘ")
        and (eff_b.get("ctrl+shift+KEY_H") == "ኋ")
        and (len(eff_b) == 27)
    )
    print("\nCase b: set_chord adds an override (first edit writes full effective table)")
    print(f"  • 'chords' field created: {'chords' in layout} (count: {len(layout.get('chords', {}))})")
    print(f"  • Target chord: Ctrl+Shift+Y -> {eff_b.get('ctrl+shift+KEY_Y')}")
    print(f"  • Result: {'PASS' if ok_b else 'FAIL'}")

    # c. set_chord without replace on an existing chord fails.
    ok_c_res, msg_c = set_chord(layout, "ctrl+shift+KEY_H", "XYZ", replace=False)
    ok_c = (not ok_c_res) and (effective_chords(layout).get("ctrl+shift+KEY_H") == "ኋ")
    print("\nCase c: set_chord without replace on existing chord fails")
    print(f"  • Call return: ok={ok_c_res}, message='{msg_c}'")
    print(f"  • Result: {'PASS' if ok_c else 'FAIL'}")

    # d. set_chord with replace=True overwrites.
    ok_d_res, msg_d = set_chord(layout, "ctrl+shift+KEY_H", "XYZ", replace=True)
    eff_d = effective_chords(layout)
    ok_d = ok_d_res and (eff_d.get("ctrl+shift+KEY_H") == "XYZ") and (eff_d.get("ctrl+shift+KEY_L") == "ሏ")
    print("\nCase d: set_chord with replace=True overwrites")
    print(f"  • Call return: ok={ok_d_res}, message='{msg_d}'")
    print(f"  • Result: {'PASS' if ok_d else 'FAIL'}")

    # f. chord on a modifier key is rejected.
    ok_f_res, msg_f = set_chord(layout, "ctrl+shift+KEY_LEFTSHIFT", "ሀ", replace=True)
    ok_f = (not ok_f_res) and ("Modifier keys (Shift, Ctrl, Alt) cannot be used" in msg_f)
    print("\nCase f: chord on a modifier key is rejected")
    print(f"  • Rejection message: '{msg_f}'")
    print(f"  • Result: {'PASS' if ok_f else 'FAIL'}")

    # g. remove_chord removes one: others remain.
    ok_g_res, msg_g = remove_chord(layout, "ctrl+shift+KEY_H")
    eff_g = effective_chords(layout)
    ok_g = ok_g_res and ("ctrl+shift+KEY_H" not in eff_g) and (eff_g.get("ctrl+shift+KEY_L") == "ሏ")
    print("\nCase g: remove_chord removes one, others remain")
    print(f"  • Removed: ctrl+shift+KEY_H ('{msg_g}')")
    print(f"  • Result: {'PASS' if ok_g else 'FAIL'}")

    # h. remove_chord removing the last entry leaves "chords": {}.
    test_h_layout = {
        "schema_version": 2,
        "name": "Single Chord Layout",
        "layers": {"base": {"KEY_A": ["አ"]}},
        "chords": {"ctrl+shift+KEY_A": "አ"},
    }
    ok_h_res, _ = remove_chord(test_h_layout, "ctrl+shift+KEY_A")
    ok_h = ok_h_res and ("chords" in test_h_layout) and (test_h_layout.get("chords") == {})
    print("\nCase h: remove_chord on last entry leaves 'chords': {}")
    print(f"  • layout['chords'] value: {test_h_layout.get('chords')}")
    print(f"  • Result: {'PASS' if ok_h else 'FAIL'}")

    # i. reset_chords removes the "chords" field completely: defaults return.
    ok_i_res, msg_i = reset_chords(layout)
    eff_i = effective_chords(layout)
    ok_i = ok_i_res and ("chords" not in layout) and (len(eff_i) == 26) and (eff_i.get("ctrl+shift+KEY_H") == "ኋ")
    print("\nCase i: reset_chords removes 'chords' field completely (defaults return)")
    print(f"  • reset_chords call: '{msg_i}'")
    print(f"  • Result: {'PASS' if ok_i else 'FAIL'}")

    # Dialog view-model cases
    vm_edit = ChordEditorViewModel(copy.deepcopy(base_layout), chord="ctrl+shift+KEY_L")
    dlg_prefill = (vm_edit.output_char == "ሏ") and (vm_edit.key_caps == ["Ctrl", "Shift", "L"])
    dlg_no_err_open = (vm_edit.visible_error is None) and vm_edit.can_save

    vm_add = ChordEditorViewModel(copy.deepcopy(base_layout), chord=None)
    dlg_add_clean = (vm_add.visible_error is None) and (not vm_add.can_save)

    vm_edit.set_output_char("")
    dlg_invalid_empty = (
        (not vm_edit.can_save)
        and (vm_edit.visible_error == "Type 1 to 4 characters, or press Choose letter...")
    )
    vm_edit.set_output_char("12345")
    dlg_invalid_len = (
        (not vm_edit.can_save)
        and (vm_edit.visible_error == "Use at most 4 characters.")
    )

    print("\n" + "=" * 80)
    checks = [
        ("Case a (defaults when no chords field)", ok_a),
        ("Case b (set_chord full table copy + override)", ok_b),
        ("Case c (refuse existing without replace)", ok_c),
        ("Case d (replace=True overwrites)", ok_d),
        ("Case f (reject modifier key chords)", ok_f),
        ("Case g (remove one, others remain)", ok_g),
        ("Case h (remove last leaves empty dict)", ok_h),
        ("Case i (reset_chords restores defaults)", ok_i),
        ("Dialog: prefill existing chord (Ctrl+Shift+L -> ሏ)", dlg_prefill),
        ("Dialog: no error on open (edit & add)", dlg_no_err_open and dlg_add_clean),
        ("Dialog: friendly error & Save disabled on invalid input", dlg_invalid_empty and dlg_invalid_len),
    ]
    for tag, passed in checks:
        print(f"smoke_chords: {tag:<54} {'PASS' if passed else 'FAIL'}")
    print("=" * 80)

    return 0 if all(p for _, p in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
