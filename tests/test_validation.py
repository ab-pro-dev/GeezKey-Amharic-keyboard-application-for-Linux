import json
from pathlib import Path
import pytest

from geezkey.core.validation import ALLOWED_KEYS, ValidationResult, validate_layout


def make_valid_layout(**overrides):
    base = {
        "schema_version": 1,
        "name": "Default Test Layout",
        "description": "A valid test layout description",
        "layers": {
            "base": {"KEY_A": "ሀ"},
            "shift": {},
        },
    }
    base.update(overrides)
    return base


def test_default_layout_file_validates():
    path = Path(__file__).resolve().parent.parent / "src" / "geezkey" / "core" / "data" / "default_layout.json"
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    result = validate_layout(data)
    assert isinstance(result, ValidationResult)
    assert result.ok is True
    assert result.errors == []
    assert result.warnings == []


@pytest.mark.parametrize("invalid_input", [None, [1, 2, 3], 42, "layout_string"])
def test_non_dict_input(invalid_input):
    result = validate_layout(invalid_input)
    assert result.ok is False
    assert len(result.errors) > 0
    assert any("root" in err.lower() or "object" in err.lower() or "dict" in err.lower() for err in result.errors)


@pytest.mark.parametrize("bad_version", [
    pytest.param("missing", id="missing"),
    pytest.param(2, id="version-2"),
    pytest.param("1", id="string-1"),
    pytest.param(1.0, id="float-1.0"),
    pytest.param(True, id="bool-True"),
])
def test_schema_version_rejection(bad_version):
    layout = make_valid_layout()
    if bad_version == "missing":
        layout.pop("schema_version", None)
    else:
        layout["schema_version"] = bad_version
    result = validate_layout(layout)
    assert result.ok is False
    assert any("schema_version" in err for err in result.errors)


@pytest.mark.parametrize("bad_name", [
    pytest.param("missing", id="missing"),
    pytest.param(1234, id="non-string-int"),
    pytest.param(None, id="non-string-none"),
    pytest.param("", id="empty"),
    pytest.param("   ", id="whitespace-only"),
    pytest.param("a" * 65, id="65-chars"),
    pytest.param("Test\nName", id="contains-newline"),
])
def test_name_invalid(bad_name):
    layout = make_valid_layout()
    if bad_name == "missing":
        layout.pop("name", None)
    else:
        layout["name"] = bad_name
    result = validate_layout(layout)
    assert result.ok is False
    assert any("name" in err for err in result.errors)


def test_name_exactly_64_chars_valid():
    layout = make_valid_layout(name="a" * 64)
    result = validate_layout(layout)
    assert result.ok is True
    assert result.errors == []


@pytest.mark.parametrize("bad_desc", [
    pytest.param(123, id="non-string"),
    pytest.param("x" * 257, id="257-chars"),
])
def test_description_invalid(bad_desc):
    layout = make_valid_layout(description=bad_desc)
    result = validate_layout(layout)
    assert result.ok is False
    assert any("description" in err for err in result.errors)


def test_description_valid_absent_and_256_chars():
    # absent description
    layout_no_desc = make_valid_layout()
    layout_no_desc.pop("description", None)
    res1 = validate_layout(layout_no_desc)
    assert res1.ok is True
    assert res1.errors == []

    # 256 chars description
    layout_256 = make_valid_layout(description="x" * 256)
    res2 = validate_layout(layout_256)
    assert res2.ok is True
    assert res2.errors == []


def test_unknown_top_level_key():
    layout = make_valid_layout(unknown_key="unexpected")
    result = validate_layout(layout)
    assert result.ok is False
    assert any("unknown_key" in err for err in result.errors)


@pytest.mark.parametrize("bad_layers", [
    pytest.param("missing", id="missing"),
    pytest.param("not-an-object", id="string"),
    pytest.param(123, id="int"),
    pytest.param(["base"], id="list"),
    pytest.param(None, id="none"),
    pytest.param({"ctrl": {}}, id="unknown-layer-ctrl"),
    pytest.param({"base": {}, "alt": {}}, id="unknown-layer-alt"),
])
def test_layers_structure_invalid(bad_layers):
    layout = make_valid_layout()
    if bad_layers == "missing":
        layout.pop("layers", None)
    else:
        layout["layers"] = bad_layers
    result = validate_layout(layout)
    assert result.ok is False
    assert any("layers" in err for err in result.errors)


def test_layers_empty_is_valid():
    layout = make_valid_layout(layers={})
    result = validate_layout(layout)
    assert result.ok is True
    assert result.errors == []


@pytest.mark.parametrize("bad_key", [
    "KEY_ENTER",
    "KEY_LEFTSHIFT",
    "KEY_BACKSPACE",
    "a",
    "KEY_a",
    "",
])
def test_key_names_rejected(bad_key):
    layout = make_valid_layout(layers={"base": {bad_key: "ሀ"}})
    result = validate_layout(layout)
    assert result.ok is False
    assert any("layers.base" in err and (bad_key in err or "key" in err) for err in result.errors)


def test_all_allowed_keys_accepted():
    # Test each key in ALLOWED_KEYS is accepted
    for key in ALLOWED_KEYS:
        layout = make_valid_layout(layers={"base": {key: "ሀ"}})
        res = validate_layout(layout)
        assert res.ok is True, f"Key {key} should be accepted, but errors: {res.errors}"


@pytest.mark.parametrize("bad_val", [
    pytest.param("ab", id="two-chars"),
    pytest.param("", id="empty-string"),
    pytest.param(5, id="integer"),
    pytest.param(None, id="none"),
    pytest.param(["ሀ"], id="list"),
    pytest.param("\n", id="newline-control-char"),
    pytest.param(" ", id="space"),
    pytest.param("\u00a0", id="non-breaking-space"),
    pytest.param("\ud800", id="lone-surrogate"),
    pytest.param("\u0344", id="non-nfc-string"),
])
def test_values_rejected(bad_val):
    layout = make_valid_layout(layers={"base": {"KEY_A": bad_val}})
    result = validate_layout(layout)
    assert result.ok is False
    assert any("layers.base.KEY_A" in err for err in result.errors)


def test_valid_ethiopic_value_accepted():
    layout = make_valid_layout(layers={"base": {"KEY_A": "ሀ"}})
    result = validate_layout(layout)
    assert result.ok is True
    assert result.errors == []


def test_duplicate_output_char_same_layer_warning():
    layout = make_valid_layout(layers={"base": {"KEY_A": "ሀ", "KEY_B": "ሀ"}})
    result = validate_layout(layout)
    assert result.ok is True
    assert result.errors == []
    assert len(result.warnings) == 1
    assert any("layers.base" in w and "ሀ" in w for w in result.warnings)


def test_same_output_char_base_and_shift_no_warning():
    layout = make_valid_layout(layers={"base": {"KEY_A": "ሀ"}, "shift": {"KEY_A": "ሀ"}})
    result = validate_layout(layout)
    assert result.ok is True
    assert result.errors == []
    assert result.warnings == []


def test_multiple_problems_all_reported():
    bad_layout = {
        "schema_version": 99,
        "name": "",
        "extra_field": "bad",
        "layers": {
            "base": {
                "KEY_ENTER": "ab",
            },
            "unknown_layer": {},
        },
    }
    result = validate_layout(bad_layout)
    assert result.ok is False
    # Multiple distinct errors must be reported, not stopping at the first
    assert len(result.errors) >= 4
    assert any("schema_version" in err for err in result.errors)
    assert any("name" in err for err in result.errors)
    assert any("extra_field" in err for err in result.errors)
    assert any("layers" in err for err in result.errors)


@pytest.mark.parametrize("fuzz_input", [
    None,
    True,
    False,
    0,
    -1,
    3.14,
    "",
    "string",
    [],
    [1, "a", None],
    {},
    {"schema_version": None},
    {"layers": None},
    {"layers": {"base": None}},
    {"layers": {"base": {"KEY_A": None}}},
    {"layers": {"base": {123: 456}}},
    {"name": 123, "layers": {"base": {"KEY_A": []}}},
    object(),
    set(),
])
def test_validation_never_raises(fuzz_input):
    res = validate_layout(fuzz_input)
    assert isinstance(res, ValidationResult)
