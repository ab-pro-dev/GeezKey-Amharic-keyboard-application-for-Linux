#!/usr/bin/env python3
"""Generator script for GeezKey layout format v2 default families table.

Generates Ethiopic consonant families and standalone vowels purely from
Unicode code points (rows of 8 starting at U+1200) without hard-coding any
Ethiopic characters. Validates all generated forms with unicodedata.name.
Outputs src/geezkey/core/data/default_layout_v2.json.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unicodedata

# Unicode starting code points for all 37 standard Ethiopic 7-form families
FAMILY_START_CODEPOINTS: dict[str, int] = {
    # Base consonants (21)
    "H": 0x1200,      # ሀ (HA)
    "L": 0x1208,      # ለ (LA)
    "M": 0x1218,      # መ (MA)
    "R": 0x1228,      # ረ (RA)
    "S": 0x1230,      # ሰ (SA)
    "SH": 0x1238,     # ሸ (SHA)
    "Q": 0x1240,      # ቀ (QA)
    "B": 0x1260,      # በ (BA)
    "V": 0x1268,      # ቨ (VA)
    "T": 0x1270,      # ተ (TA)
    "C": 0x1278,      # ቸ (CA)
    "N": 0x1290,      # ነ (NA)
    "K": 0x12A8,      # ከ (KA)
    "W": 0x12C8,      # ወ (WA)
    "Z": 0x12D8,      # ዘ (ZA)
    "Y": 0x12E8,      # የ (YA)
    "D": 0x12F0,      # ደ (DA)
    "J": 0x1300,      # ጀ (JA)
    "G": 0x1308,      # ገ (GA)
    "F": 0x1348,      # ፈ (FA)
    "P": 0x1350,      # ፐ (PA)

    # Shifted consonants (15)
    "HH": 0x1210,     # ሐ (HHA)
    "SZ": 0x1220,     # ሠ (SZA)
    "QH": 0x1250,     # ቐ (QHA)
    "X": 0x1280,      # ኀ (XA)
    "NY": 0x1298,     # ኘ (NYA)
    "KX": 0x12B8,     # ኸ (KXA)
    "PHARYNGEAL": 0x12D0, # ዐ (PHARYNGEAL A / Ayin)
    "ZH": 0x12E0,     # ዠ (ZHA)
    "DD": 0x12F8,     # ዸ (DDA)
    "GG": 0x1318,     # ጘ (GGA)
    "TH": 0x1320,     # ጠ (THA)
    "CH": 0x1328,     # ጨ (CHA)
    "PH": 0x1330,     # ጰ (PHA)
    "TS": 0x1338,     # ጸ (TSA)
    "TZ": 0x1340,     # ፀ (TZA)

    # Standalone vowel family (1)
    "GLOTTAL": 0x12A0, # አ (GLOTTAL A)
}

EXPECTED_NAME_SUFFIXES: list[str] = ["A", "U", "I", "AA", "EE", "E", "O"]


def generate_family(start_cp: int) -> tuple[list[str], list[str]]:
    """Generate 7 forms for a family from code point, verifying Unicode names."""
    characters: list[str] = []
    unicode_names: list[str] = []

    for offset in range(7):
        cp = start_cp + offset
        char = chr(cp)
        name = unicodedata.name(char)
        expected_sfx = EXPECTED_NAME_SUFFIXES[offset]
        if not name.endswith(expected_sfx):
            raise ValueError(
                f"Character {hex(cp)} '{name}' does not end with expected suffix '{expected_sfx}'"
            )
        characters.append(char)
        unicode_names.append(name)

    return characters, unicode_names


def build_default_layout_v2_data() -> dict[str, object]:
    """Build the complete layout format v2 dictionary with validated families."""
    # 1. Generate all families
    all_families: dict[str, list[str]] = {}
    for family_key, start_cp in FAMILY_START_CODEPOINTS.items():
        chars, _ = generate_family(start_cp)
        all_families[family_key] = chars

    # 2. Vowel configuration
    vowels_table = {
        "KEY_A": 1,
        "KEY_U": 2,
        "KEY_I": 3,
        "KEY_E": 5,
        "KEY_O": 7,
    }
    double_press_table = {
        "KEY_A": 4,
    }
    standalone_vowels = all_families["GLOTTAL"]

    # 3. Base layer consonant keys
    base_consonants: dict[str, str] = {
        "KEY_B": "B",
        "KEY_C": "C",
        "KEY_D": "D",
        "KEY_F": "F",
        "KEY_G": "G",
        "KEY_H": "H",
        "KEY_J": "J",
        "KEY_K": "K",
        "KEY_L": "L",
        "KEY_M": "M",
        "KEY_N": "N",
        "KEY_P": "P",
        "KEY_Q": "Q",
        "KEY_R": "R",
        "KEY_S": "S",
        "KEY_T": "T",
        "KEY_V": "V",
        "KEY_W": "W",
        "KEY_X": "SH",
        "KEY_Y": "Y",
        "KEY_Z": "Z",
    }

    base_layer: dict[str, object] = {}
    for key, fam_name in base_consonants.items():
        base_layer[key] = all_families[fam_name]

    # Base layer direct entries (digits and punctuation)
    for digit in range(10):
        base_layer[f"KEY_{digit}"] = str(digit)
    base_layer["KEY_DOT"] = unicodedata.lookup("ETHIOPIC FULL STOP")
    base_layer["KEY_COMMA"] = unicodedata.lookup("ETHIOPIC COMMA")
    base_layer["KEY_SEMICOLON"] = unicodedata.lookup("ETHIOPIC SEMICOLON")

    # 4. Shift layer consonant keys
    shift_consonants: dict[str, str] = {
        "KEY_T": "TH",          # ጠ
        "KEY_C": "CH",          # ጨ
        "KEY_P": "PH",          # ጰ
        "KEY_N": "NY",          # ኘ
        "KEY_Z": "ZH",          # ዠ
        "KEY_H": "HH",          # ሐ
        "KEY_X": "X",           # ኀ
        "KEY_S": "SZ",          # ሠ
        "KEY_K": "KX",          # ኸ
        "KEY_Q": "QH",          # ቐ
        "KEY_D": "DD",          # ዸ
        "KEY_G": "GG",          # ጘ
        "KEY_J": "TS",          # ጸ
        "KEY_Y": "TZ",          # ፀ
        "KEY_A": "PHARYNGEAL",  # ዐ
    }

    shift_layer: dict[str, object] = {}
    for key, fam_name in shift_consonants.items():
        shift_layer[key] = all_families[fam_name]

    # Shift layer direct entries (Ethiopic syllable እ and punctuation)
    shift_layer["KEY_E"] = unicodedata.lookup("ETHIOPIC SYLLABLE GLOTTAL E")
    shift_layer["KEY_SEMICOLON"] = unicodedata.lookup("ETHIOPIC WORDSPACE")
    shift_layer["KEY_SLASH"] = unicodedata.lookup("ETHIOPIC QUESTION MARK")

    return {
        "schema_version": 2,
        "name": "Default (Amharic Vowel-Combination)",
        "description": "Default Amharic layout with vowel-combination typing for GeezKey",
        "vowels": vowels_table,
        "double_press": double_press_table,
        "standalone_vowels": standalone_vowels,
        "layers": {
            "base": base_layer,
            "shift": shift_layer,
        },
    }


def print_mapping_table(data: dict[str, object]) -> None:
    """Print human-readable table of proposed mappings and judgement calls."""
    layers = data["layers"]  # type: ignore[index]
    base = layers["base"]    # type: ignore[index]
    shift = layers["shift"]  # type: ignore[index]

    print("=" * 80)
    print("PROPOSED GEEZKEY LAYOUT FORMAT v2 KEY MAPPINGS")
    print("=" * 80)
    print("\n[1] Standalone Vowels (reserved keys: a, e, i, o, u):")
    vowels = data["standalone_vowels"]  # type: ignore[index]
    print(f"  a  -> 1st: {vowels[0]} | u -> 2nd: {vowels[1]} | i -> 3rd: {vowels[2]}")
    print(f"  aa -> 4th: {vowels[3]} | e -> 5th: {vowels[4]} | Shift+E -> 6th: {shift.get('KEY_E')} | o -> 7th: {vowels[6]}")

    print("\n[2] Base Layer Consonants (21 keys):")
    print(f"  {'Key':<8} {'Family':<8} {'1st':<4} {'2nd':<4} {'3rd':<4} {'4th':<4} {'5th':<4} {'6th (alone)':<12} {'7th':<4}")
    print("  " + "-" * 60)
    for key, forms in sorted(base.items()):
        if isinstance(forms, list):
            k = key.replace("KEY_", "").lower()
            print(f"  {k:<8} {forms[0]:<8} {forms[0]:<4} {forms[1]:<4} {forms[2]:<4} {forms[3]:<4} {forms[4]:<4} {forms[5]:<12} {forms[6]:<4}")

    print("\n[3] Shift Layer Consonants (15 keys):")
    print(f"  {'Key':<8} {'Family':<8} {'1st':<4} {'2nd':<4} {'3rd':<4} {'4th':<4} {'5th':<4} {'6th (alone)':<12} {'7th':<4}")
    print("  " + "-" * 60)
    for key, forms in sorted(shift.items()):
        if isinstance(forms, list):
            k = "Shift+" + key.replace("KEY_", "")
            print(f"  {k:<8} {forms[0]:<8} {forms[0]:<4} {forms[1]:<4} {forms[2]:<4} {forms[3]:<4} {forms[4]:<4} {forms[5]:<12} {forms[6]:<4}")

    print("\n[4] Direct Entry Punctuation:")
    print(f"  Period (.)          -> {base.get('KEY_DOT')} (Ethiopic full stop U+1362)")
    print(f"  Comma (,)           -> {base.get('KEY_COMMA')} (Ethiopic comma U+1363)")
    print(f"  Semicolon (;)       -> {base.get('KEY_SEMICOLON')} (Ethiopic semicolon U+1364)")
    print(f"  Shift+Semicolon (:) -> {shift.get('KEY_SEMICOLON')} (Ethiopic wordspace U+1361)")
    print(f"  Shift+Slash (?)     -> {shift.get('KEY_SLASH')} (Ethiopic question mark U+1367)")

    print("\n" + "=" * 80)
    print("LIST OF JUDGEMENT CALLS & RATIONALE")
    print("=" * 80)
    judgement_calls = [
        (
            "KEY_X (base) -> ሸ (SHA) vs ኀ (XA)",
            "ሸ is extremely frequent in modern Amharic (e.g. ሺህ, ሻይ, ሸዋ), while ኀ is rare and largely archaic/liturgical. Assigning ሸ to the single unassigned base consonant key 'x' makes typing fast and intuitive, matching Pinyin/SERA precedents."
        ),
        (
            "Shift+H -> ሐ (HHA) vs ኀ (XA)",
            "ሐ (ሐመር ሀ) is much more common in modern everyday vocabulary (ሐምሌ, ሕዝብ, ሕይወት) than ኀ (ብዙኃን ሀ). ሐ is placed on the primary shifted H key."
        ),
        (
            "Shift+X -> ኀ (XA)",
            "Provides an accessible location for the third 'h' (ኀ) paired with base key X."
        ),
        (
            "Shift+S -> ሠ (SZ) vs ሸ (SHA)",
            "With ሸ placed on base 'x', Shift+S cleanly pairs with base 's' (ሰ) to provide the second 's' (ንጉሥ ሠ)."
        ),
        (
            "Shift+A -> ዐ (PHARYNGEAL A / Ayin)",
            "ዐ is phonetically the pharyngeal glottal counterpart of አ. Placing ዐ on Shift+A allows typing ዐ + vowel to generate the full 7 forms of ዐ (ዐ ዑ ዒ ዓ ዔ ዕ ዖ), consistent with SERA."
        ),
        (
            "Shift+J -> ጸ (TSA) and Shift+Y -> ፀ (TZA)",
            "The ejective sibilants/affricates ጸ and ፀ do not have dedicated single-character Latin counterparts. Placing ጸ on Shift+J (right index home-cluster) and ፀ on Shift+Y keeps both adjacent and easily reachable."
        ),
        (
            "Shift+E -> እ (GLOTTAL E)",
            "The 6th vowel form 'ə' (እ) is reached directly via Shift+E, committing any pending consonant. A second 'e' after 'e' commits and starts a new standalone ኤ."
        ),
    ]
    for title, rationale in judgement_calls:
        print(f"\n• {title}:")
        print(f"  {rationale}")
    print("\n" + "=" * 80)


def main() -> None:
    data = build_default_layout_v2_data()

    # Determine output path relative to repo root
    repo_root = Path(__file__).resolve().parent.parent
    out_file = repo_root / "src" / "geezkey" / "core" / "data" / "default_layout_v2.json"
    out_file.parent.mkdir(parents=True, exist_ok=True)

    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(f"Successfully generated layout v2 default file: {out_file}")
    print_mapping_table(data)


if __name__ == "__main__":
    main()
