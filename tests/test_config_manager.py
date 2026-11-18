import json
from pathlib import Path
import pytest

from geezkey.core.config_manager import ConfigManager
from geezkey.core.validation import ValidationResult


def test_ensure_initialized_idempotent(tmp_path: Path):
    cfg = ConfigManager(tmp_path)
    cfg.ensure_initialized()

    layouts_dir = tmp_path / "layouts"
    default_json = layouts_dir / "default.json"
    config_json = tmp_path / "config.json"

    assert layouts_dir.is_dir()
    assert default_json.is_file()
    assert config_json.is_file()

    # Check content of default layout
    bundled_path = Path(__file__).resolve().parent.parent / "src" / "geezkey" / "core" / "data" / "default_layout_v2.json"
    bundled_data = json.loads(bundled_path.read_text(encoding="utf-8"))
    created_data = json.loads(default_json.read_text(encoding="utf-8"))
    assert created_data == bundled_data

    # Modify config to test idempotence / no data loss on second call
    config_json.write_text('{"custom": "value"}', encoding="utf-8")
    default_json.write_text('{"modified": true}', encoding="utf-8")

    cfg.ensure_initialized()
    assert json.loads(config_json.read_text(encoding="utf-8")) == {"custom": "value"}
    assert json.loads(default_json.read_text(encoding="utf-8")) == {"modified": True}


def test_load_layout_missing_file_fallback(tmp_path: Path):
    cfg = ConfigManager(tmp_path)
    cfg.ensure_initialized()

    layout, res = cfg.load_layout("nonexistent")
    assert isinstance(res, ValidationResult)
    assert res.ok is False
    assert any("not found" in err.lower() for err in res.errors)
    assert "Default" in layout["name"]
    assert layout.get("schema_version") == 2


def test_load_layout_oversized_file_fallback(tmp_path: Path):
    cfg = ConfigManager(tmp_path)
    cfg.ensure_initialized()

    oversized = " " * (1024 * 1024 + 10)
    huge_file = tmp_path / "layouts" / "huge.json"
    huge_file.write_text(oversized, encoding="utf-8")

    layout, res = cfg.load_layout("huge")
    assert res.ok is False
    assert any("size" in err.lower() or "limit" in err.lower() for err in res.errors)
    assert "Default" in layout["name"]
    assert layout.get("schema_version") == 2


def test_load_layout_malformed_json_fallback(tmp_path: Path):
    cfg = ConfigManager(tmp_path)
    cfg.ensure_initialized()

    broken = tmp_path / "layouts" / "broken.json"
    broken.write_text('{"schema_version": 1, "name": ', encoding="utf-8")

    layout, res = cfg.load_layout("broken")
    assert res.ok is False
    assert any("parse" in err.lower() or "json" in err.lower() for err in res.errors)
    assert "Default" in layout["name"]
    assert layout.get("schema_version") == 2


def test_load_layout_invalid_schema_fallback(tmp_path: Path):
    cfg = ConfigManager(tmp_path)
    cfg.ensure_initialized()

    invalid = tmp_path / "layouts" / "invalid.json"
    invalid.write_text('{"schema_version": 99, "name": "Bad"}', encoding="utf-8")

    layout, res = cfg.load_layout("invalid")
    assert res.ok is False
    assert any("schema_version" in err for err in res.errors)
    assert "Default" in layout["name"]
    assert layout.get("schema_version") == 2


def test_last_known_good_fallback_ordering(tmp_path: Path):
    cfg = ConfigManager(tmp_path)
    cfg.ensure_initialized()

    layout_a = {
        "schema_version": 1,
        "name": "Layout A Custom",
        "description": "Good custom layout",
        "layers": {"base": {"KEY_A": "ሀ"}},
    }
    save_res = cfg.save_layout("layout_a", layout_a)
    assert save_res.ok is True

    # 1. Load good layout A
    loaded_a, res_a = cfg.load_layout("layout_a")
    assert res_a.ok is True
    assert loaded_a["name"] == "Layout A Custom"

    # 2. Now attempt to load an invalid layout B
    invalid_b = tmp_path / "layouts" / "layout_b.json"
    invalid_b.write_text('{"schema_version": 99}', encoding="utf-8")

    fallback_layout, res_b = cfg.load_layout("layout_b")
    assert res_b.ok is False
    # Fallback MUST be layout A, NOT the bundled default
    assert fallback_layout["name"] == "Layout A Custom"
    assert fallback_layout["layers"]["base"]["KEY_A"] == "ሀ"


def test_save_layout_valid_atomic(tmp_path: Path):
    cfg = ConfigManager(tmp_path)
    cfg.ensure_initialized()

    good_layout = {
        "schema_version": 1,
        "name": "My Custom Layout",
        "description": "Custom layout test",
        "layers": {"base": {"KEY_B": "ለ"}, "shift": {}},
    }

    res = cfg.save_layout("custom", good_layout)
    assert res.ok is True
    assert res.errors == []

    target_file = tmp_path / "layouts" / "custom.json"
    assert target_file.is_file()

    saved_data = json.loads(target_file.read_text(encoding="utf-8"))
    assert saved_data == good_layout


def test_save_layout_invalid_rejected_writes_nothing(tmp_path: Path):
    cfg = ConfigManager(tmp_path)
    cfg.ensure_initialized()

    bad_layout = {
        "schema_version": 2,  # invalid version
        "name": "Bad",
        "layers": {},
    }

    res = cfg.save_layout("bad", bad_layout)
    assert res.ok is False
    assert len(res.errors) > 0

    target_file = tmp_path / "layouts" / "bad.json"
    assert not target_file.exists()


@pytest.mark.parametrize("unsafe_name", [
    "../evil",
    "../../evil",
    "/etc/passwd",
    "evil/bad",
    "evil\\bad",
    "",
    "   ",
    "a\x00b",
    None,
    123,
])
def test_save_layout_unsafe_name_rejected(tmp_path: Path, unsafe_name):
    cfg = ConfigManager(tmp_path)
    cfg.ensure_initialized()

    valid_layout = {
        "schema_version": 1,
        "name": "Good",
        "layers": {"base": {"KEY_A": "ሀ"}},
    }
    res = cfg.save_layout(unsafe_name, valid_layout)
    assert res.ok is False
    assert len(res.errors) > 0


def test_list_layouts(tmp_path: Path):
    cfg = ConfigManager(tmp_path)
    cfg.ensure_initialized()

    # Initially has default.json
    assert cfg.list_layouts() == ["default"]

    # Save additional layouts
    cfg.save_layout("zebra", {"schema_version": 1, "name": "Z", "layers": {}})
    cfg.save_layout("alpha", {"schema_version": 1, "name": "A", "layers": {}})

    assert cfg.list_layouts() == ["alpha", "default", "zebra"]


def test_never_raises_on_bad_inputs(tmp_path: Path):
    cfg = ConfigManager(tmp_path)
    # Without ensure_initialized:
    assert cfg.list_layouts() == []

    layout, res = cfg.load_layout(None)
    assert res.ok is False

    res_save = cfg.save_layout(None, None)
    assert res_save.ok is False
