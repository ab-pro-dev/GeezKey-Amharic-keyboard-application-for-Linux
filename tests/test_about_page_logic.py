"""Unit tests for About page logic and version extraction."""

from pathlib import Path

from geezkey.app.about_page import (
    APP_DESCRIPTION,
    APP_NAME,
    GITHUB_URL,
    LICENSE_NAME,
    get_app_version,
)


def test_get_app_version_real_file():
    """Verify reading version from GeezKey's real pyproject.toml returns 1.0.0rc1."""
    version = get_app_version()
    assert version == "1.0.0rc1"


def test_get_app_version_custom_path(tmp_path: Path):
    """Verify reading from a valid pyproject.toml at a specified path."""
    custom_toml = tmp_path / "pyproject.toml"
    custom_toml.write_text(
        '[project]\nname = "custom-geez"\nversion = "1.2.3"\n',
        encoding="utf-8",
    )
    assert get_app_version(custom_toml) == "1.2.3"


def test_get_app_version_missing_file(tmp_path: Path):
    """Missing pyproject.toml should gracefully return 'unknown' and not raise."""
    nonexistent = tmp_path / "does_not_exist.toml"
    assert get_app_version(nonexistent) == "unknown"


def test_get_app_version_malformed_toml(tmp_path: Path):
    """Corrupted/invalid TOML syntax should gracefully return 'unknown'."""
    broken = tmp_path / "broken.toml"
    broken.write_text("invalid = [toml syntax", encoding="utf-8")
    assert get_app_version(broken) == "unknown"


def test_get_app_version_missing_fields(tmp_path: Path):
    """TOML missing [project] table or version field should return 'unknown'."""
    no_version = tmp_path / "no_version.toml"
    no_version.write_text('[project]\nname = "test"\n', encoding="utf-8")
    assert get_app_version(no_version) == "unknown"

    empty_toml = tmp_path / "empty.toml"
    empty_toml.write_text("", encoding="utf-8")
    assert get_app_version(empty_toml) == "unknown"


def test_about_constants():
    """Check metadata constants for GeezKey."""
    assert APP_NAME == "GeezKey"
    assert "Amharic" in APP_DESCRIPTION
    assert "github.com/ab-pro-dev/GeezKey-Amharic-keyboard-application-for-Linux" in GITHUB_URL
    assert LICENSE_NAME == "MIT"
