"""Unit tests for GeezKey layout format v2 validation, migration, and generator."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unicodedata

import pytest

from geezkey.core.layout_v2 import (
    DEFAULT_DOUBLE_PRESS_TABLE,
    DEFAULT_STANDALONE_VOWELS,
    DEFAULT_VOWELS_TABLE,
    convert_v1_to_v2,
    validate_layout_v2,
)
from scripts.gen_default_families import (
    EXPECTED_NAME_SUFFIXES,
    FAMILY_START_CODEPOINTS,
    build_default_layout_v2_data,
    generate_family,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_validate_layout_v2_valid_default():
    """Verify that default_layout_v2.json passes v2 schema validation."""
    v2_path = REPO_ROOT / "src" / "geezkey" / "core" / "data" / "default_layout_v2.json"
    assert v2_path.is_file()

    with open(v2_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    res = validate_layout_v2(data)
    assert res.ok is True
    assert res.errors == []


def test_validate_layout_v2_wrong_family_length():
    """Verify rejection when a consonant family list does not have 7 or 8 forms."""
    data = build_default_layout_v2_data()
    # Provide 6 forms instead of 7 or 8
    data["layers"]["base"]["KEY_H"] = ["ሀ", "ሁ", "ሂ", "ሃ", "ሄ", "ህ"]  # type: ignore[index]

    res = validate_layout_v2(data)
    assert res.ok is False
    assert any("family must contain 7 or 8 forms" in err for err in res.errors)


def test_validate_layout_v2_eight_form_and_labialized_accepted():
    """Verify acceptance when a family has 8 forms and optional labialized section is present."""
    data = build_default_layout_v2_data()
    # Provide 8 forms for KEY_H (8th is ሇ)
    data["layers"]["base"]["KEY_H"] = ["ሀ", "ሁ", "ሂ", "ሃ", "ሄ", "ህ", "ሆ", "ሇ"]  # type: ignore[index]
    data["labialized"] = {}

    res = validate_layout_v2(data)
    assert res.ok is True


def test_validate_layout_v2_empty_form():
    """Verify rejection when a family form is an empty string."""
    data = build_default_layout_v2_data()
    fam = list(data["layers"]["base"]["KEY_H"])  # type: ignore[index]
    fam[2] = ""
    data["layers"]["base"]["KEY_H"] = fam  # type: ignore[index]

    res = validate_layout_v2(data)
    assert res.ok is False
    assert any("exactly one character" in err for err in res.errors)


def test_validate_layout_v2_bad_key():
    """Verify rejection when an invalid evdev key name is used."""
    data = build_default_layout_v2_data()
    data["layers"]["base"]["KEY_INVALID_KEY"] = ["ሀ", "ሁ", "ሂ", "ሃ", "ሄ", "ህ", "ሆ"]  # type: ignore[index]

    res = validate_layout_v2(data)
    assert res.ok is False
    assert any("invalid key name 'KEY_INVALID_KEY'" in err for err in res.errors)


def test_validate_layout_v2_unknown_field():
    """Verify rejection when unknown top-level fields are present."""
    data = build_default_layout_v2_data()
    data["unknown_attribute"] = "illegal"

    res = validate_layout_v2(data)
    assert res.ok is False
    assert any("unknown_attribute: unknown top-level key" in err for err in res.errors)


def test_validate_layout_v2_bad_vowel_table():
    """Verify rejection for missing, empty, or out-of-range vowel tables."""
    # 1. Empty vowels
    data1 = build_default_layout_v2_data()
    data1["vowels"] = {}
    res1 = validate_layout_v2(data1)
    assert res1.ok is False
    assert any("vowels: cannot be empty" in err for err in res1.errors)

    # 2. Out-of-range order (< 1 or > 7)
    data2 = build_default_layout_v2_data()
    data2["vowels"]["KEY_A"] = 8  # type: ignore[index]
    res2 = validate_layout_v2(data2)
    assert res2.ok is False
    assert any("order must be integer in range 1-7" in err for err in res2.errors)

    # 3. Invalid vowel key
    data3 = build_default_layout_v2_data()
    data3["vowels"]["KEY_NONEXISTENT"] = 1  # type: ignore[index]
    res3 = validate_layout_v2(data3)
    assert res3.ok is False
    assert any("invalid key name 'KEY_NONEXISTENT'" in err for err in res3.errors)


def test_convert_v1_to_v2_in_memory(tmp_path: Path):
    """Verify in-memory migration from v1 to v2 preserves Amharic text and leaves file untouched."""
    v1_file = tmp_path / "custom_v1.json"
    original_v1_content = {
        "schema_version": 1,
        "name": "Custom Amharic v1",
        "description": "Legacy layout with direct character mapping",
        "layers": {
            "base": {
                "KEY_A": "ሀ",
                "KEY_S": "ሰ",
                "KEY_D": "ደ",
                "KEY_F": "ፈ",
            },
            "shift": {
                "KEY_A": "ሃ",
            },
        },
    }

    # Write file to disk
    v1_file.write_text(json.dumps(original_v1_content, indent=2), encoding="utf-8")
    mtime_before = v1_file.stat().st_mtime_ns

    # Convert in-memory
    converted = convert_v1_to_v2(original_v1_content)

    # Assert converted v2 structure
    assert converted["schema_version"] == 2
    assert converted["name"] == "Custom Amharic v1"
    assert converted["vowels"] == DEFAULT_VOWELS_TABLE
    assert converted["double_press"] == DEFAULT_DOUBLE_PRESS_TABLE
    assert converted["standalone_vowels"] == DEFAULT_STANDALONE_VOWELS

    # Amharic characters remain intact as direct entries
    assert converted["layers"]["base"]["KEY_A"] == "ሀ"
    assert converted["layers"]["base"]["KEY_S"] == "ሰ"
    assert converted["layers"]["base"]["KEY_D"] == "ደ"
    assert converted["layers"]["base"]["KEY_F"] == "ፈ"
    assert converted["layers"]["shift"]["KEY_A"] == "ሃ"

    # Converted layout must pass v2 validation
    val_res = validate_layout_v2(converted)
    assert val_res.ok is True

    # Assert disk file and input dict remain 100% untouched
    assert original_v1_content["schema_version"] == 1
    assert "vowels" not in original_v1_content
    assert v1_file.stat().st_mtime_ns == mtime_before
    disk_data = json.loads(v1_file.read_text(encoding="utf-8"))
    assert disk_data["schema_version"] == 1
    assert "vowels" not in disk_data


def test_generator_all_families_unicode_names_and_orders():
    """Verify that all 37 families are generated from code points with exact Unicode syllable names."""
    assert len(FAMILY_START_CODEPOINTS) == 37

    for fam_name, start_cp in FAMILY_START_CODEPOINTS.items():
        chars, names = generate_family(start_cp)
        assert len(chars) == 7
        assert len(names) == 7

        for idx, (char, name) in enumerate(zip(chars, names)):
            expected_sfx = EXPECTED_NAME_SUFFIXES[idx]
            assert name.endswith(expected_sfx), f"{name} should end with {expected_sfx}"
            assert unicodedata.name(char) == name


def test_generator_no_duplicates_in_layers():
    """Verify that generated layout has 21 base and 15 shift consonant families with no duplicates."""
    data = build_default_layout_v2_data()
    base = data["layers"]["base"]  # type: ignore[index]
    shift = data["layers"]["shift"]  # type: ignore[index]

    base_families = [v for v in base.values() if isinstance(v, list)]
    shift_families = [v for v in shift.values() if isinstance(v, list)]

    assert len(base_families) == 21, f"Expected 21 base consonant families, got {len(base_families)}"
    assert len(shift_families) == 15, f"Expected 15 shift consonant families, got {len(shift_families)}"

    # Check 1st forms uniqueness
    base_1st = [fam[0] for fam in base_families]
    shift_1st = [fam[0] for fam in shift_families]

    assert len(set(base_1st)) == 21, "Duplicate families found within base layer"
    assert len(set(shift_1st)) == 15, "Duplicate families found within shift layer"
    assert set(base_1st).isdisjoint(set(shift_1st)), "Base and shift layers share consonant families"


def test_no_gtk_or_ibus_imports_in_layout_v2():
    """Verify that layout_v2 is purely standard library with zero gi/Gtk/IBus imports."""
    import ast

    module_path = REPO_ROOT / "src" / "geezkey" / "core" / "layout_v2.py"
    tree = ast.parse(module_path.read_text(encoding="utf-8"))

    forbidden_modules = {"gi", "Gtk", "Gdk", "Adw", "IBus"}
    imported: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imported.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imported.add(node.module.split(".")[0])

    found = imported.intersection(forbidden_modules)
    assert not found, f"Forbidden UI/IBus imports found in layout_v2: {found}"
