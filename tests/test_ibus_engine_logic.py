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


def test_engine_reloads_on_focus_in_when_layout_changes(tmp_path):
    from pathlib import Path
    from geezkey.core.config_manager import ConfigManager
    from geezkey.core.layout_manager import set_active_layout
    from geezkey.ibus.engine import GeezKeyEngine

    p = Path(tmp_path)
    cm = ConfigManager(p)
    cm.ensure_initialized()

    engine = GeezKeyEngine(config_dir=p)
    assert engine.current_signature is not None
    assert engine.current_signature[0] == "default"

    # Create and activate custom layout
    cm.save_layout(
        "custom",
        {
            "schema_version": 1,
            "name": "Custom",
            "layers": {"base": {"KEY_A": "ሀ"}, "shift": {}},
        },
    )
    set_active_layout(cm, "custom")

    # Trigger focus_in
    engine.do_focus_in()
    assert engine.current_signature[0] == "custom"


def test_engine_reload_failure_retains_previous_engine(tmp_path):
    from pathlib import Path
    from unittest.mock import patch
    from geezkey.core.config_manager import ConfigManager
    from geezkey.ibus.engine import GeezKeyEngine

    p = Path(tmp_path)
    cm = ConfigManager(p)
    cm.ensure_initialized()

    engine = GeezKeyEngine(config_dir=p)
    old_mapping = engine.mapping_engine

    with patch("geezkey.ibus.engine.init_mapping_engine", side_effect=RuntimeError("disk error")):
        (cm.layouts_dir / "default.json").touch()
        engine.do_enable()
        # Old mapping engine kept, no exception raised
        assert engine.mapping_engine is old_mapping

