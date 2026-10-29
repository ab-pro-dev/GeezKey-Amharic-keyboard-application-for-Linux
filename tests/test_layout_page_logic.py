import json
from pathlib import Path

from geezkey.app.layout_page import build_keyboard_rows

BUNDLED_DEFAULT_PATH = (
    Path(__file__).resolve().parent.parent
    / "src"
    / "geezkey"
    / "core"
    / "data"
    / "default_layout.json"
)


def test_build_keyboard_rows_shape():
    rows = build_keyboard_rows({})
    assert len(rows) == 5
    # Row 1 has 13 keys + Backspace = 14
    assert len(rows[0]) == 14
    # Row 2 has Tab + 13 keys = 14
    assert len(rows[1]) == 14
    # Row 3 has Caps + 11 keys + Enter = 13
    assert len(rows[2]) == 13
    # Row 4 has Shift + 10 keys + Shift = 12
    assert len(rows[3]) == 12
    # Row 5 has Ctrl + Super + Alt + Space + Alt + Super + Ctrl = 7
    assert len(rows[4]) == 7


def test_build_keyboard_rows_empty_layout():
    rows = build_keyboard_rows({})
    for row in rows:
        for key in row:
            assert key["base_char"] is None
            assert key["shift_char"] is None
            assert isinstance(key["label"], str)


def test_build_keyboard_rows_real_default_layout():
    with open(BUNDLED_DEFAULT_PATH, "r", encoding="utf-8") as f:
        layout = json.load(f)

    rows = build_keyboard_rows(layout)
    mapped_keys = {
        key["evdev_name"]: key["base_char"]
        for row in rows
        for key in row
        if key["base_char"] is not None
    }

    assert mapped_keys == {
        "KEY_A": "ሀ",
        "KEY_S": "ሰ",
        "KEY_D": "ደ",
        "KEY_F": "ፈ",
        "KEY_G": "ገ",
    }

    # Verify unmapped keys return None
    key_map = {
        key["evdev_name"]: key for row in rows for key in row if key["evdev_name"]
    }
    assert key_map["KEY_Z"]["base_char"] is None
    assert key_map["KEY_1"]["base_char"] is None
    assert key_map["KEY_SPACE"]["base_char"] is None


def test_build_keyboard_rows_with_shift_layer():
    layout = {
        "schema_version": 1,
        "name": "Shift Test",
        "layers": {
            "base": {
                "KEY_A": "ሀ",
                "KEY_B": "ለ",
            },
            "shift": {
                "KEY_A": "ኀ",
                "KEY_B": "ሉ",
            },
        },
    }

    rows = build_keyboard_rows(layout)
    key_map = {
        key["evdev_name"]: key for row in rows for key in row if key["evdev_name"]
    }

    assert key_map["KEY_A"]["base_char"] == "ሀ"
    assert key_map["KEY_A"]["shift_char"] == "ኀ"
    assert key_map["KEY_B"]["base_char"] == "ለ"
    assert key_map["KEY_B"]["shift_char"] == "ሉ"
    assert key_map["KEY_C"]["base_char"] is None
    assert key_map["KEY_C"]["shift_char"] is None


def test_build_keyboard_rows_defensive():
    # Non-dict inputs should not raise exceptions
    rows_none = build_keyboard_rows(None)
    assert len(rows_none) == 5

    rows_bad = build_keyboard_rows({"layers": "invalid"})  # type: ignore
    assert len(rows_bad) == 5

    # Spacers/non-allowed keys always have None
    for row in rows_bad:
        for key in row:
            if key["evdev_name"] is None:
                assert key["base_char"] is None
                assert key["shift_char"] is None
