"""Unit tests for layout manager operations."""

import json
from pathlib import Path

import pytest

from geezkey.core.config_manager import ConfigManager
from geezkey.core.layout_manager import (
    copy_private_backup,
    create_layout,
    ensure_private_permissions,
    export_layout,
    get_active_layout,
    import_layout,
    install_bundled_v2_layout,
    layout_signature,
    migrate_to_vowel,
    needs_reload,
    restore_default_layout,
    set_active_layout,
    tidy_preferences,
)

SAMPLE_VALID_LAYOUT = {
    "schema_version": 1,
    "name": "Custom Amharic Layout",
    "layers": {
        "base": {
            "KEY_A": "ሀ",
            "KEY_B": "ለ",
        },
        "shift": {
            "KEY_A": "ሃ",
            "KEY_B": "ሉ",
        },
    },
}

SAMPLE_VALID_V2_LAYOUT = {
    "schema_version": 2,
    "name": "Custom Vowel Layout",
    "description": "Amharic vowel layout",
    "vowels": {
        "KEY_A": 3,
        "KEY_U": 1,
        "KEY_I": 2,
        "KEY_E": 4,
        "KEY_O": 7,
    },
    "double_press": {},
    "standalone_vowels": ["አ", "ኡ", "ኢ", "ኣ", "ኤ", "እ", "ኦ"],
    "layers": {
        "base": {
            "KEY_B": ["በ", "ቡ", "ቢ", "ባ", "ቤ", "ብ", "ቦ"],
            "KEY_1": "1",
        },
        "shift": {
            "KEY_E": "እ",
        },
    },
}


def test_set_active_layout_success(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    save_res = cm.save_layout("amharic_custom", SAMPLE_VALID_LAYOUT)
    assert save_res.ok is True

    res = set_active_layout(cm, "amharic_custom")
    assert res.ok is True
    assert "Active layout set to 'amharic_custom'" in res.message
    assert get_active_layout(cm) == "amharic_custom"

    with open(cm.config_file, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    assert cfg.get("current_layout") == "amharic_custom"


def test_set_active_layout_nonexistent_name_fails(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    res = set_active_layout(cm, "nonexistent_layout")
    assert res.ok is False
    assert "does not exist" in res.message.lower()
    assert get_active_layout(cm) == "default"


def test_set_active_layout_invalid_layout_fails_and_config_unchanged(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    orig_config = cm.config_file.read_text(encoding="utf-8")

    broken_file = cm.layouts_dir / "broken.json"
    broken_file.write_text('{"schema_version": 999}', encoding="utf-8")

    res = set_active_layout(cm, "broken")
    assert res.ok is False
    assert "validation" in res.message.lower() or "failed" in res.message.lower()
    assert cm.config_file.read_text(encoding="utf-8") == orig_config
    assert get_active_layout(cm) == "default"


def test_set_active_layout_invalid_name_fails(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    res1 = set_active_layout(cm, "../traversal")
    assert res1.ok is False

    res2 = set_active_layout(cm, "foo/bar")
    assert res2.ok is False

    res3 = set_active_layout(cm, "")
    assert res3.ok is False


def test_create_layout_success(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    res = create_layout(cm, "custom_layout", copy_from="default")
    assert res.ok is True
    assert (cm.layouts_dir / "custom_layout.json").is_file()

    loaded, val = cm.load_layout("custom_layout")
    assert val.ok is True
    assert loaded["name"] == "custom_layout"


def test_create_layout_duplicate_name_refused(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    res1 = create_layout(cm, "my_custom")
    assert res1.ok is True

    res2 = create_layout(cm, "my_custom")
    assert res2.ok is False
    assert "already exists" in res2.message.lower()


def test_create_layout_invalid_names_refused(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    res1 = create_layout(cm, "../sneaky")
    assert res1.ok is False
    assert "invalid" in res1.message.lower()

    res2 = create_layout(cm, "sub/dir")
    assert res2.ok is False

    res3 = create_layout(cm, "sub\\dir")
    assert res3.ok is False

    res4 = create_layout(cm, "")
    assert res4.ok is False


def test_create_layout_nonexistent_source_refused(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    res = create_layout(cm, "fresh", copy_from="no_such_source")
    assert res.ok is False
    assert "does not exist" in res.message.lower()


def test_export_then_import_roundtrip(tmp_path: Path):
    cm1 = ConfigManager(tmp_path / "cm1")
    cm1.ensure_initialized()

    save_res = cm1.save_layout("vowel_test", SAMPLE_VALID_V2_LAYOUT)
    assert save_res.ok is True

    export_path = tmp_path / "exports" / "exported_layout.json"
    exp_res = export_layout(cm1, "vowel_test", export_path)
    assert exp_res.ok is True
    assert export_path.is_file()

    # Verify UTF-8 characters are intact and unescaped
    raw_content = export_path.read_text(encoding="utf-8")
    assert "በ" in raw_content
    assert "\\u" not in raw_content

    # Import into second config manager
    cm2 = ConfigManager(tmp_path / "cm2")
    cm2.ensure_initialized()

    imp_res = import_layout(cm2, export_path, new_name="imported_vowel")
    assert imp_res.ok is True

    imported_data, val = cm2.load_layout("imported_vowel")
    assert val.ok is True
    assert imported_data["layers"]["base"]["KEY_B"][0] == "በ"
    assert imported_data["layers"]["shift"]["KEY_E"] == "እ"


def test_import_oversized_file_rejected(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    oversized = tmp_path / "oversized.json"
    # Write 1 MB + 100 bytes
    oversized.write_bytes(b" " * (1024 * 1024 + 100))

    res = import_layout(cm, oversized)
    assert res.ok is False
    assert "exceeds limit" in res.message.lower()


def test_import_invalid_json_rejected(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    broken = tmp_path / "broken.json"
    broken.write_text("NOT VALID JSON {[", encoding="utf-8")

    res = import_layout(cm, broken)
    assert res.ok is False
    assert "invalid json" in res.message.lower()


def test_import_failing_validation_rejected(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    # Old v1 layout rejected with clear message
    v1_layout = tmp_path / "v1_layout.json"
    v1_layout.write_text('{"schema_version": 1, "name": "old"}', encoding="utf-8")
    res_v1 = import_layout(cm, v1_layout)
    assert res_v1.ok is False
    assert "Old-style layouts (schema_version 1) are no longer supported. Please import a vowel layout (schema_version 2)." in res_v1.message

    # Invalid v2 layout schema rejected with validation failed
    invalid_layout = tmp_path / "invalid_schema.json"
    invalid_layout.write_text('{"schema_version": 2, "name": "bad"}', encoding="utf-8")
    res = import_layout(cm, invalid_layout)
    assert res.ok is False
    assert "validation failed" in res.message.lower()


def test_import_name_collision_refused_without_overwrite(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    orig_default = (cm.layouts_dir / "default.json").read_text(encoding="utf-8")

    fake_default = tmp_path / "default.json"
    fake_default.write_text(json.dumps(SAMPLE_VALID_V2_LAYOUT), encoding="utf-8")

    # Name collision based on source stem 'default'
    res = import_layout(cm, fake_default)
    assert res.ok is False
    assert "already exists" in res.message.lower()
    # Ensure existing default was NOT overwritten
    assert (cm.layouts_dir / "default.json").read_text(encoding="utf-8") == orig_default

    # Explicit name collision
    res_explicit = import_layout(cm, fake_default, new_name="default")
    assert res_explicit.ok is False
    assert "already exists" in res_explicit.message.lower()

    # Success when given a non-colliding name
    res_success = import_layout(cm, fake_default, new_name="renamed_layout")
    assert res_success.ok is True
    assert (cm.layouts_dir / "renamed_layout.json").is_file()


def test_import_returns_warnings_for_duplicate_characters(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    import copy
    layout_with_duplicates = copy.deepcopy(SAMPLE_VALID_V2_LAYOUT)
    # Add a duplicate direct character to base layer (KEY_2 also maps to "1")
    layout_with_duplicates["layers"]["base"]["KEY_2"] = "1"

    dup_file = tmp_path / "duplicates.json"
    dup_file.write_text(
        json.dumps(layout_with_duplicates, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    res = import_layout(cm, dup_file)
    assert res.ok is True
    assert len(res.warnings) > 0
    assert any("duplicate" in w.lower() for w in res.warnings)


def test_restore_default_layout(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    # Create and set active layout to a custom layout
    cm.save_layout("active_custom", SAMPLE_VALID_LAYOUT)
    set_active_layout(cm, "active_custom")
    assert get_active_layout(cm) == "active_custom"

    # Mutate default.json
    mutated_content = {
        "schema_version": 1,
        "name": "Mutated Default",
        "layers": {"base": {}, "shift": {}},
    }
    (cm.layouts_dir / "default.json").write_text(
        json.dumps(mutated_content), encoding="utf-8"
    )

    # Restore default layout
    res = restore_default_layout(cm)
    assert res.ok is True

    # default.json.bak created with mutated content
    bak_path = cm.layouts_dir / "default.json.bak"
    assert bak_path.is_file()
    assert json.loads(bak_path.read_text(encoding="utf-8"))["name"] == "Mutated Default"

    # default.json restored
    restored = json.loads((cm.layouts_dir / "default.json").read_text(encoding="utf-8"))
    assert restored["name"] == "Default" or "layers" in restored

    # Active layout unchanged
    assert get_active_layout(cm) == "active_custom"

    # Calling restore again replaces the older .bak cleanly
    res2 = restore_default_layout(cm)
    assert res2.ok is True
    assert bak_path.is_file()


def test_layout_signature_stable_when_nothing_changes(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    sig1 = layout_signature(cm)
    sig2 = layout_signature(cm)

    assert sig1 == sig2
    assert sig1[0] == "default"
    assert isinstance(sig1[1], int)
    assert isinstance(sig1[2], int)
    assert needs_reload(sig1, sig2) is False


def test_layout_signature_changes_after_active_layout_rewritten(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    sig1 = layout_signature(cm)

    # Rewrite default.json layout file with updated content
    default_file = cm.layouts_dir / "default.json"
    content = json.loads(default_file.read_text(encoding="utf-8"))
    content["description"] = "Updated description"
    default_file.write_text(json.dumps(content), encoding="utf-8")

    sig2 = layout_signature(cm)

    assert sig1 != sig2
    assert sig1[0] == sig2[0] == "default"
    assert sig1[2] != sig2[2]
    assert needs_reload(sig1, sig2) is True


def test_layout_signature_changes_after_config_current_layout_changes(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    create_layout(cm, "custom_target")
    sig1 = layout_signature(cm)

    set_active_layout(cm, "custom_target")
    sig2 = layout_signature(cm)

    assert sig1 != sig2
    assert sig1[0] == "default"
    assert sig2[0] == "custom_target"
    assert needs_reload(sig1, sig2) is True


def test_layout_signature_missing_config_or_layout_file_stable(tmp_path: Path):
    # Completely empty folder (missing config.json and missing layouts directory)
    empty_cm = ConfigManager(tmp_path / "empty_dir")

    sig1 = layout_signature(empty_cm)
    assert sig1[0] == "default"
    assert sig1[1] is None
    assert sig1[2] is None

    sig2 = layout_signature(empty_cm)
    assert sig1 == sig2
    assert needs_reload(sig1, sig2) is False

    # Config references a layout file that does not exist
    empty_cm.config_dir.mkdir(parents=True, exist_ok=True)
    empty_cm.config_file.write_text('{"current_layout": "missing_layout"}', encoding="utf-8")

    sig3 = layout_signature(empty_cm)
    assert sig3[0] == "missing_layout"
    assert isinstance(sig3[1], int)
    assert sig3[2] is None

    sig4 = layout_signature(empty_cm)
    assert sig3 == sig4


def test_needs_reload_helper():
    sig_a = ("default", 1000, 2000)
    sig_b = ("default", 1000, 2000)
    sig_c = ("custom", 1000, 2000)
    sig_d = ("default", 9999, 2000)
    sig_e = ("default", 1000, 9999)

    assert needs_reload(None, sig_a) is True
    assert needs_reload(sig_a, sig_b) is False
    assert needs_reload(sig_a, sig_c) is True
    assert needs_reload(sig_a, sig_d) is True
    assert needs_reload(sig_a, sig_e) is True


def test_install_bundled_v2_layout(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    ok, msg = install_bundled_v2_layout(cm, name="vowel")
    assert ok is True
    assert "Installed vowel layout 'vowel'" in msg
    assert (cm.layouts_dir / "vowel.json").is_file()

    # Second install under same name fails (collision)
    ok2, msg2 = install_bundled_v2_layout(cm, name="vowel")
    assert ok2 is False
    assert "already exists" in msg2

    # Invalid name fails
    ok3, msg3 = install_bundled_v2_layout(cm, name="../bad_name")
    assert ok3 is False


def test_install_bundled_v2_layout_cli(tmp_path: Path, capsys):
    from geezkey.main import main

    ret = main(["geezkey", "--install-vowel-layout"], config_dir=tmp_path)
    captured = capsys.readouterr()
    assert ret == 0
    assert "Installed vowel layout 'vowel'" in captured.out
    assert (tmp_path / "layouts" / "vowel.json").is_file()

    # Second run exits 1 without crash
    ret2 = main(["geezkey", "--install-vowel-layout"], config_dir=tmp_path)
    captured2 = capsys.readouterr()
    assert ret2 == 1
    assert "already exists" in captured2.out


def test_v2_list_layouts(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    ok, _ = install_bundled_v2_layout(cm, name="vowel")
    assert ok is True

    layouts = cm.list_layouts()
    assert "default" in layouts
    assert "vowel" in layouts


def test_v2_set_active_layout(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    ok, _ = install_bundled_v2_layout(cm, name="vowel")
    assert ok is True

    res = set_active_layout(cm, "vowel")
    assert res.ok is True
    assert get_active_layout(cm) == "vowel"


def test_v2_create_layout(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    ok, _ = install_bundled_v2_layout(cm, name="vowel")
    assert ok is True

    # Copy v2 layout to vowel_custom
    res = create_layout(cm, "vowel_custom", copy_from="vowel")
    assert res.ok is True
    assert (cm.layouts_dir / "vowel_custom.json").is_file()

    copied_data, val_res = cm.load_layout("vowel_custom")
    assert val_res.ok is True
    assert copied_data.get("schema_version") == 2
    assert copied_data.get("name") == "vowel_custom"
    assert "vowel_sequences" in copied_data


def test_v2_export_layout(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    ok, _ = install_bundled_v2_layout(cm, name="vowel")
    assert ok is True

    export_path = tmp_path / "exports" / "exported_vowel.json"
    res = export_layout(cm, "vowel", export_path)
    assert res.ok is True
    assert export_path.is_file()

    with open(export_path, "r", encoding="utf-8") as f:
        exported_data = json.load(f)
    assert exported_data.get("schema_version") == 2
    # Ensure Amharic characters remain intact
    assert "በ" in exported_data["layers"]["base"]["KEY_B"]
    assert exported_data["layers"]["shift"]["KEY_SEMICOLON"] == "፡"


def test_v2_import_layout_roundtrip(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    ok, _ = install_bundled_v2_layout(cm, name="vowel")
    assert ok is True

    export_path = tmp_path / "exports" / "exported_vowel.json"
    res_exp = export_layout(cm, "vowel", export_path)
    assert res_exp.ok is True

    # Import exported v2 layout under a new name
    res_imp = import_layout(cm, export_path, new_name="imported_vowel")
    assert res_imp.ok is True
    assert (cm.layouts_dir / "imported_vowel.json").is_file()

    imported_data, val_res = cm.load_layout("imported_vowel")
    assert val_res.ok is True
    assert imported_data.get("schema_version") == 2
    assert imported_data["layers"]["shift"]["KEY_SEMICOLON"] == "፡"
    assert imported_data["layers"]["base"]["KEY_B"][0] == "በ"


def test_v2_restore_default_layout_restores_bundled_v2(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    # Overwrite default.json with modified content
    default_path = cm.layouts_dir / "default.json"
    with open(default_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    data["name"] = "Modified Default"
    default_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    # restore_default_layout restores bundled v2 default and writes .bak
    res = restore_default_layout(cm)
    assert res.ok is True
    assert "Default layout restored" in res.message
    assert (cm.layouts_dir / "default.json.bak").is_file()

    with open(default_path, "r", encoding="utf-8") as f:
        cur_data = json.load(f)
    assert cur_data.get("schema_version") == 2
    assert "Default" in cur_data.get("name")


def test_create_layout_rejects_v1_source(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()

    # Write a v1 layout to disk
    (cm.layouts_dir / "old_v1.json").write_text(
        json.dumps(SAMPLE_VALID_LAYOUT), encoding="utf-8"
    )

    res = create_layout(cm, "from_v1", copy_from="old_v1")
    assert res.ok is False
    assert "schema_version 1" in res.message or "no longer supported" in res.message


def test_migrate_to_vowel_from_v1(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    # Simulate an existing v1 installation
    cm.config_dir.mkdir(parents=True, exist_ok=True)
    cm.layouts_dir.mkdir(parents=True, exist_ok=True)
    # v1 layout
    (cm.layouts_dir / "default.json").write_text(
        json.dumps(SAMPLE_VALID_LAYOUT), encoding="utf-8"
    )
    # config with current_layout default and no migrated_to_vowel
    cfg_data = {"current_layout": "default", "preferences": {"autostart": True}}
    cm.config_file.write_text(json.dumps(cfg_data), encoding="utf-8")

    migrated, msg = migrate_to_vowel(cm)
    assert migrated is True
    assert "Migrated to vowel mode" in msg

    # Backup created
    bak_path = cm.config_dir / "config.json.pre-vowel.bak"
    assert bak_path.is_file()
    assert json.loads(bak_path.read_text(encoding="utf-8")) == cfg_data

    # Vowel layout installed
    assert (cm.layouts_dir / "vowel.json").is_file()

    # Old layout file default.json untouched
    assert json.loads((cm.layouts_dir / "default.json").read_text(encoding="utf-8")) == SAMPLE_VALID_LAYOUT

    # Config updated
    new_cfg = json.loads(cm.config_file.read_text(encoding="utf-8"))
    assert new_cfg.get("current_layout") == "vowel"
    assert new_cfg.get("preferences", {}).get("migrated_to_vowel") is True


def test_migrate_to_vowel_already_v2(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()  # Initializes with v2 default

    migrated, msg = migrate_to_vowel(cm)
    assert migrated is False
    assert "already a vowel layout" in msg.lower()
    assert not (cm.config_dir / "config.json.pre-vowel.bak").exists()


def test_migrate_to_vowel_already_migrated_flag(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.ensure_initialized()
    # Set flag
    cfg = json.loads(cm.config_file.read_text(encoding="utf-8"))
    cfg.setdefault("preferences", {})["migrated_to_vowel"] = True
    cm.config_file.write_text(json.dumps(cfg), encoding="utf-8")

    migrated, msg = migrate_to_vowel(cm)
    assert migrated is False
    assert "already migrated" in msg.lower()


def test_migrate_to_vowel_missing_config(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    # Empty dir, no config.json
    migrated, msg = migrate_to_vowel(cm)
    assert (cm.layouts_dir / "default.json").is_file()
    assert (cm.config_file).is_file()
    # It initialized default as v2, so active layout is v2
    cfg = json.loads(cm.config_file.read_text(encoding="utf-8"))
    assert cfg.get("current_layout") in ("default", "vowel")


def test_migrate_to_vowel_preserves_existing_vowel_json(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.config_dir.mkdir(parents=True, exist_ok=True)
    cm.layouts_dir.mkdir(parents=True, exist_ok=True)
    # v1 layout
    (cm.layouts_dir / "default.json").write_text(
        json.dumps(SAMPLE_VALID_LAYOUT), encoding="utf-8"
    )
    # Pre-existing custom vowel.json
    custom_vowel = dict(SAMPLE_VALID_V2_LAYOUT)
    custom_vowel["description"] = "User custom vowel layout"
    (cm.layouts_dir / "vowel.json").write_text(
        json.dumps(custom_vowel), encoding="utf-8"
    )
    cm.config_file.write_text(json.dumps({"current_layout": "default"}), encoding="utf-8")

    migrated, msg = migrate_to_vowel(cm)
    assert migrated is True
    # Verify custom vowel was NOT overwritten
    loaded = json.loads((cm.layouts_dir / "vowel.json").read_text(encoding="utf-8"))
    assert loaded["description"] == "User custom vowel layout"


def test_tidy_preferences_removes_obsolete_key(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.config_dir.mkdir(parents=True, exist_ok=True)
    initial_config = {
        "current_layout": "vowel",
        "preferences": {
            "previous_layout": "default",
            "theme": "dark",
            "compose_timeout_ms": 1500,
        },
    }
    cm.config_file.write_text(json.dumps(initial_config, indent=2), encoding="utf-8")

    result = tidy_preferences(cm)
    assert result is True

    updated = json.loads(cm.config_file.read_text(encoding="utf-8"))
    assert "previous_layout" not in updated["preferences"]
    assert updated["preferences"]["theme"] == "dark"
    assert updated["preferences"]["compose_timeout_ms"] == 1500
    assert updated["current_layout"] == "vowel"


def test_tidy_preferences_no_write_when_clean(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.config_dir.mkdir(parents=True, exist_ok=True)
    clean_config = {
        "current_layout": "vowel",
        "preferences": {
            "theme": "system",
            "compose_timeout_ms": 1500,
        },
    }
    cm.config_file.write_text(json.dumps(clean_config, indent=2), encoding="utf-8")
    mtime_before = cm.config_file.stat().st_mtime_ns

    result = tidy_preferences(cm)
    assert result is False
    assert cm.config_file.stat().st_mtime_ns == mtime_before


def test_tidy_preferences_invalid_or_missing_config_does_not_raise(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    # 1. Missing file
    assert tidy_preferences(cm) is False

    # 2. Corrupted file
    cm.config_dir.mkdir(parents=True, exist_ok=True)
    cm.config_file.write_text("NOT JSON!", encoding="utf-8")
    assert tidy_preferences(cm) is False

    # 3. Non-dict JSON
    cm.config_file.write_text("[1, 2, 3]", encoding="utf-8")
    assert tidy_preferences(cm) is False

    # 4. Non-dict preferences
    cm.config_file.write_text(json.dumps({"preferences": "not a dict"}), encoding="utf-8")
    assert tidy_preferences(cm) is False


def test_private_backup_default_json_bak_mode_0600(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.layouts_dir.mkdir(parents=True, exist_ok=True)
    default_file = cm.layouts_dir / "default.json"
    default_file.write_text("{}", encoding="utf-8")

    res = restore_default_layout(cm)
    assert res.ok is True
    bak_file = cm.layouts_dir / "default.json.bak"
    assert bak_file.is_file()
    assert (bak_file.stat().st_mode & 0o777) == 0o600


def test_private_backup_tightens_existing_default_json_bak(tmp_path: Path):
    import os
    cm = ConfigManager(tmp_path)
    cm.layouts_dir.mkdir(parents=True, exist_ok=True)
    default_file = cm.layouts_dir / "default.json"
    default_file.write_text("{}", encoding="utf-8")
    bak_file = cm.layouts_dir / "default.json.bak"
    bak_file.write_text("old-backup", encoding="utf-8")
    os.chmod(bak_file, 0o644)
    assert (bak_file.stat().st_mode & 0o777) == 0o644

    res = restore_default_layout(cm)
    assert res.ok is True
    assert (bak_file.stat().st_mode & 0o777) == 0o600


def test_private_backup_pre_vowel_bak_mode_0600(tmp_path: Path):
    cm = ConfigManager(tmp_path)
    cm.config_dir.mkdir(parents=True, exist_ok=True)
    cm.layouts_dir.mkdir(parents=True, exist_ok=True)
    (cm.layouts_dir / "default.json").write_text(
        json.dumps(SAMPLE_VALID_LAYOUT), encoding="utf-8"
    )
    cm.config_file.write_text(
        json.dumps({"current_layout": "default"}), encoding="utf-8"
    )

    migrated, msg = migrate_to_vowel(cm)
    assert migrated is True
    bak_file = cm.config_dir / "config.json.pre-vowel.bak"
    assert bak_file.is_file()
    assert (bak_file.stat().st_mode & 0o777) == 0o600


def test_private_backup_tightens_existing_pre_vowel_bak(tmp_path: Path):
    import os
    cm = ConfigManager(tmp_path)
    cm.config_dir.mkdir(parents=True, exist_ok=True)
    bak_file = cm.config_dir / "config.json.pre-vowel.bak"
    bak_file.write_text("{}", encoding="utf-8")
    os.chmod(bak_file, 0o644)
    assert (bak_file.stat().st_mode & 0o777) == 0o644

    # Run migrate_to_vowel
    migrate_to_vowel(cm)
    assert (bak_file.stat().st_mode & 0o777) == 0o600


def test_fresh_init_creates_private_permissions(tmp_path: Path):
    cm = ConfigManager(tmp_path / "geezkey")
    cm.ensure_initialized()

    assert (cm.config_dir.stat().st_mode & 0o777) == 0o700
    assert (cm.layouts_dir.stat().st_mode & 0o777) == 0o700
    assert (cm.config_file.stat().st_mode & 0o777) == 0o600
    assert ((cm.layouts_dir / "default.json").stat().st_mode & 0o777) == 0o600


def test_ensure_private_permissions_tightens_existing_and_skips_symlinks(tmp_path: Path):
    import os
    base = tmp_path / "geezkey"
    cm = ConfigManager(base)

    base.mkdir(mode=0o775)
    os.chmod(base, 0o775)
    cm.layouts_dir.mkdir(mode=0o775)
    os.chmod(cm.layouts_dir, 0o775)

    cm.config_file.write_text("{}", encoding="utf-8")
    os.chmod(cm.config_file, 0o644)

    pre_vowel_bak = base / "config.json.pre-vowel.bak"
    pre_vowel_bak.write_text("{}", encoding="utf-8")
    os.chmod(pre_vowel_bak, 0o644)

    l_file = cm.layouts_dir / "custom.json"
    l_file.write_text("{}", encoding="utf-8")
    os.chmod(l_file, 0o644)

    bak_file = cm.layouts_dir / "custom.json.bak"
    bak_file.write_text("{}", encoding="utf-8")
    os.chmod(bak_file, 0o644)

    # Symlink pointing to an outside file
    outside_file = tmp_path / "outside.json"
    outside_file.write_text("{}", encoding="utf-8")
    os.chmod(outside_file, 0o644)

    symlink_file = cm.layouts_dir / "symlink.json"
    symlink_file.symlink_to(outside_file)

    ensure_private_permissions(cm)

    assert (base.stat().st_mode & 0o777) == 0o700
    assert (cm.layouts_dir.stat().st_mode & 0o777) == 0o700
    assert (cm.config_file.stat().st_mode & 0o777) == 0o600
    assert (pre_vowel_bak.stat().st_mode & 0o777) == 0o600
    assert (l_file.stat().st_mode & 0o777) == 0o600
    assert (bak_file.stat().st_mode & 0o777) == 0o600
    # Outside file must remain untouched
    assert (outside_file.stat().st_mode & 0o777) == 0o644


def test_ensure_private_permissions_missing_directory_does_not_raise(tmp_path: Path):
    cm = ConfigManager(tmp_path / "nonexistent")
    # Must not raise
    ensure_private_permissions(cm)


def test_export_layout_keeps_default_permissions(tmp_path: Path):
    import os
    cm = ConfigManager(tmp_path / "geezkey")
    cm.ensure_initialized()

    export_dest = tmp_path / "exported_layout.json"
    res = export_layout(cm, "default", export_dest)
    assert res.ok is True
    assert export_dest.is_file()

    cur_umask = os.umask(0)
    os.umask(cur_umask)
    expected_mode = 0o666 & ~cur_umask
    assert (export_dest.stat().st_mode & 0o777) == expected_mode





def test_rules_and_eighth_form_export_import(tmp_path):
    cm = ConfigManager(tmp_path / "config")
    cm.ensure_initialized()
    layout, result = cm.load_layout("default")
    assert result.ok
    layout["typing_rules"] = {"bwa": "ቧ", "buu": "ቧ", "nY": "ኝ"}
    layout["layers"]["base"]["KEY_B"].append("ቧ")
    layout["chords"] = {"ctrl+shift+KEY_B": "ቧ"}
    assert cm.save_layout("custom", layout).ok
    path = tmp_path / "example.json"
    assert export_layout(cm, "custom", path).ok
    assert import_layout(cm, path, new_name="reloaded").ok
    restored, result = cm.load_layout("reloaded")
    assert result.ok
    for key in ("layers", "typing_rules", "chords", "consonant_sequences", "vowel_sequences"):
        assert restored[key] == layout[key]
