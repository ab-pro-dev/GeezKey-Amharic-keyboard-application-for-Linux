import inspect
import pytest

from geezkey.core.mapping_engine import MappingEngine
from geezkey.core.validation import ALLOWED_KEYS


SAMPLE_LAYOUT = {
    "schema_version": 1,
    "name": "Sample Layout",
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


def test_base_layer_mapping():
    engine = MappingEngine(SAMPLE_LAYOUT)
    assert engine.resolve("KEY_A", shift=False, ctrl=False, alt=False, meta=False) == "ሀ"
    assert engine.resolve("KEY_B", shift=False, ctrl=False, alt=False, meta=False) == "ለ"


def test_shift_layer_mapping():
    engine = MappingEngine(SAMPLE_LAYOUT)
    assert engine.resolve("KEY_B", shift=True, ctrl=False, alt=False, meta=False) == "ሉ"


def test_key_in_base_not_in_shift_returns_none():
    engine = MappingEngine(SAMPLE_LAYOUT)
    # KEY_A is in base layer ("ሀ"), but not in shift layer
    assert engine.resolve("KEY_A", shift=True, ctrl=False, alt=False, meta=False) is None


@pytest.mark.parametrize("ctrl,alt,meta", [
    (True, False, False),
    (False, True, False),
    (False, False, True),
    (True, True, False),
    (True, False, True),
    (False, True, True),
    (True, True, True),
])
@pytest.mark.parametrize("shift", [False, True])
def test_modifiers_win_always_none(ctrl, alt, meta, shift):
    engine = MappingEngine(SAMPLE_LAYOUT)
    # Any of ctrl, alt, meta active must force None regardless of shift or key
    assert engine.resolve("KEY_A", shift=shift, ctrl=ctrl, alt=alt, meta=meta) is None
    assert engine.resolve("KEY_B", shift=shift, ctrl=ctrl, alt=alt, meta=meta) is None


def test_key_not_in_allowed_keys_returns_none():
    sneaky_layout = {
        "schema_version": 1,
        "name": "Sneaky",
        "layers": {
            "base": {
                "KEY_ENTER": "ሀ",
                "KEY_BACKSPACE": "ለ",
            },
            "shift": {
                "KEY_ENTER": "ሁ",
            },
        },
    }
    engine = MappingEngine(sneaky_layout)
    assert engine.resolve("KEY_ENTER", shift=False, ctrl=False, alt=False, meta=False) is None
    assert engine.resolve("KEY_ENTER", shift=True, ctrl=False, alt=False, meta=False) is None
    assert engine.resolve("KEY_BACKSPACE", shift=False, ctrl=False, alt=False, meta=False) is None
    assert engine.resolve("NOT_A_KEY", shift=False, ctrl=False, alt=False, meta=False) is None


def test_key_in_allowed_keys_absent_from_layers_returns_none():
    engine = MappingEngine(SAMPLE_LAYOUT)
    # KEY_C is in ALLOWED_KEYS, but not in SAMPLE_LAYOUT
    assert "KEY_C" in ALLOWED_KEYS
    assert engine.resolve("KEY_C", shift=False, ctrl=False, alt=False, meta=False) is None
    assert engine.resolve("KEY_C", shift=True, ctrl=False, alt=False, meta=False) is None


def test_empty_layout_resolves_all_to_none():
    empty_layout = {"schema_version": 1, "name": "Empty", "layers": {}}
    engine = MappingEngine(empty_layout)
    for key in ("KEY_A", "KEY_B", "KEY_SPACE", "KEY_0"):
        assert engine.resolve(key, shift=False, ctrl=False, alt=False, meta=False) is None
        assert engine.resolve(key, shift=True, ctrl=False, alt=False, meta=False) is None


@pytest.mark.parametrize("malformed_layout", [
    {},
    {"name": "Missing layers"},
    {"layers": None},
    {"layers": []},
    {"layers": "not-a-dict"},
    {"layers": {"base": None}},
    {"layers": {"base": "not-a-dict"}},
    {"layers": {"shift": None}},
    {"layers": {"base": {"KEY_A": None}}},
])
def test_defensive_malformed_layout(malformed_layout):
    engine = MappingEngine(malformed_layout)
    assert engine.resolve("KEY_A", shift=False, ctrl=False, alt=False, meta=False) is None
    assert engine.resolve("KEY_A", shift=True, ctrl=False, alt=False, meta=False) is None


@pytest.mark.parametrize("bad_key", [
    "",
    None,
    123,
    ["KEY_A"],
    {},
])
def test_resolve_never_raises_for_bad_key(bad_key):
    engine = MappingEngine(SAMPLE_LAYOUT)
    assert engine.resolve(bad_key, shift=False, ctrl=False, alt=False, meta=False) is None
    assert engine.resolve(bad_key, shift=True, ctrl=False, alt=False, meta=False) is None


@pytest.mark.parametrize("bad_mod", [None, 0, 1, "yes", []])
def test_resolve_never_raises_for_unusual_modifier_types(bad_mod):
    engine = MappingEngine(SAMPLE_LAYOUT)
    # Should not raise for truthy/falsy non-bools
    res = engine.resolve("KEY_A", shift=bad_mod, ctrl=False, alt=False, meta=False)
    assert res in ("ሀ", None)


def test_no_gi_gtk_ibus_imports_in_engine():
    import geezkey.core.mapping_engine as mod
    source = inspect.getsource(mod)
    for forbidden in ("gi", "Gtk", "IBus"):
        assert f"import {forbidden}" not in source
        assert f"from {forbidden}" not in source
        assert f"import gi.repository" not in source
