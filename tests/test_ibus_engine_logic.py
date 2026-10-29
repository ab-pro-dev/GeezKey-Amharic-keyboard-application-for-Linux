import pytest

from geezkey.core.mapping_engine import MappingEngine
from geezkey.ibus.engine import decide_commit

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


@pytest.fixture
def sample_engine() -> MappingEngine:
    return MappingEngine(SAMPLE_LAYOUT)


def test_decide_commit_known_base_mapping(sample_engine: MappingEngine):
    result = decide_commit(
        sample_engine, "KEY_A", shift=False, ctrl=False, alt=False, meta=False
    )
    assert result == "ሀ"


def test_decide_commit_known_shift_mapping(sample_engine: MappingEngine):
    result = decide_commit(
        sample_engine, "KEY_B", shift=True, ctrl=False, alt=False, meta=False
    )
    assert result == "ሉ"


def test_decide_commit_ctrl_held_returns_none(sample_engine: MappingEngine):
    result = decide_commit(
        sample_engine, "KEY_A", shift=False, ctrl=True, alt=False, meta=False
    )
    assert result is None


def test_decide_commit_alt_or_meta_held_returns_none(sample_engine: MappingEngine):
    assert (
        decide_commit(
            sample_engine, "KEY_A", shift=False, ctrl=False, alt=True, meta=False
        )
        is None
    )
    assert (
        decide_commit(
            sample_engine, "KEY_A", shift=False, ctrl=False, alt=False, meta=True
        )
        is None
    )


def test_decide_commit_unknown_key_returns_none(sample_engine: MappingEngine):
    result = decide_commit(
        sample_engine, "KEY_Z", shift=False, ctrl=False, alt=False, meta=False
    )
    assert result is None


def test_decide_commit_invalid_key_returns_none(sample_engine: MappingEngine):
    result = decide_commit(
        sample_engine, "NOT_A_KEY", shift=False, ctrl=False, alt=False, meta=False
    )
    assert result is None
