"""Configuration and layout file manager for GeezKey."""

import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any

from geezkey.core.layout_v2 import validate_layout_v2
from geezkey.core.validation import ValidationResult, validate_layout

BUNDLED_DEFAULT_PATH = Path(__file__).resolve().parent / "data" / "default_layout_v2.json"
MAX_LAYOUT_FILE_SIZE = 1024 * 1024  # 1 MB


def get_user_config_dir() -> Path:
    """Return user configuration directory respecting XDG_CONFIG_HOME."""
    xdg = os.environ.get("XDG_CONFIG_HOME")
    if xdg:
        return Path(xdg) / "geezkey"
    return Path.home() / ".config" / "geezkey"


class ConfigManager:
    """Manages user configuration and layout files."""

    def __init__(self, config_dir: Path | str | None = None) -> None:
        if config_dir is None:
            self.config_dir = get_user_config_dir()
        else:
            self.config_dir = Path(config_dir)
        self.layouts_dir = self.config_dir / "layouts"
        self.config_file = self.config_dir / "config.json"
        self._last_known_good: dict[str, Any] | None = None

    def _load_bundled_default(self) -> dict[str, Any]:
        try:
            with open(BUNDLED_DEFAULT_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {
                "schema_version": 2,
                "name": "Default",
                "layers": {"base": {}, "shift": {}},
            }

    def _get_fallback_layout(self) -> dict[str, Any]:
        if self._last_known_good is not None:
            return json.loads(json.dumps(self._last_known_good))
        return self._load_bundled_default()

    def _is_safe_filename(self, name: Any) -> bool:
        if not isinstance(name, str):
            return False
        stripped = name.strip()
        if not stripped or len(stripped) > 64:
            return False
        if "/" in stripped or "\\" in stripped or "\x00" in stripped:
            return False
        if ".." in stripped:
            return False
        return True

    def _resolve_layout_name(self, name: Any) -> str | None:
        if not self._is_safe_filename(name):
            return None
        clean = name.strip()
        if clean.endswith(".json"):
            clean = clean[:-5]
        if not self._is_safe_filename(clean):
            return None
        return clean

    def ensure_initialized(self) -> None:
        """Create configuration and default layout files if not already present."""
        try:
            self.layouts_dir.mkdir(parents=True, exist_ok=True)
            default_target = self.layouts_dir / "default.json"

            if not default_target.exists():
                if BUNDLED_DEFAULT_PATH.exists():
                    shutil.copyfile(BUNDLED_DEFAULT_PATH, default_target)
                else:
                    default_target.write_text(
                        json.dumps(self._load_bundled_default(), indent=2),
                        encoding="utf-8",
                    )

            if not self.config_file.exists():
                minimal_config = {"current_layout": "default"}
                self.config_file.write_text(
                    json.dumps(minimal_config, indent=2),
                    encoding="utf-8",
                )
        except Exception:
            pass

    def load_layout(self, name: str | Any) -> tuple[dict[str, Any], ValidationResult]:
        """Load and validate a layout by name.

        Falls back to last-known-good layout (or bundled default) on failure.
        """
        fallback = self._get_fallback_layout()
        clean_name = self._resolve_layout_name(name)
        if clean_name is None:
            return fallback, ValidationResult(
                errors=[f"Layout name is invalid or unsafe: {name!r}"]
            )

        target_file = self.layouts_dir / f"{clean_name}.json"
        if not target_file.is_file():
            return fallback, ValidationResult(errors=[f"Layout file not found: {name}"])

        try:
            size = target_file.stat().st_size
            if size > MAX_LAYOUT_FILE_SIZE:
                return fallback, ValidationResult(
                    errors=[f"Layout file size ({size} bytes) exceeds limit of 1 MB"]
                )

            with open(target_file, "r", encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError as exc:
            return fallback, ValidationResult(
                errors=[f"Failed to parse JSON in {name}: {exc}"]
            )
        except Exception as exc:
            return fallback, ValidationResult(
                errors=[f"Error reading layout {name}: {exc}"]
            )

        if isinstance(data, dict) and data.get("schema_version") == 2:
            res = validate_layout_v2(data)
        else:
            res = validate_layout(data)
        if not res.ok:
            return fallback, res

        self._last_known_good = json.loads(json.dumps(data))
        return data, res

    def save_layout(self, name: str | Any, data: Any) -> ValidationResult:
        """Validate and atomically save a layout file."""
        clean_name = self._resolve_layout_name(name)
        if clean_name is None:
            return ValidationResult(
                errors=[f"Layout name is invalid or unsafe: {name!r}"]
            )

        if isinstance(data, dict) and data.get("schema_version") == 2:
            res = validate_layout_v2(data)
        else:
            res = validate_layout(data)
        if not res.ok:
            return res

        try:
            self.layouts_dir.mkdir(parents=True, exist_ok=True)
            target_path = self.layouts_dir / f"{clean_name}.json"

            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.layouts_dir,
                delete=False,
            ) as temp_file:
                temp_file.write(json.dumps(data, ensure_ascii=False, indent=2))
                temp_path = Path(temp_file.name)

            os.replace(temp_path, target_path)
            return res
        except Exception as exc:
            return ValidationResult(errors=[f"Failed to save layout {name}: {exc}"])

    def list_layouts(self) -> list[str]:
        """Return names of available layouts, sorted, without extension."""
        try:
            if not self.layouts_dir.is_dir():
                return []
            return sorted(p.stem for p in self.layouts_dir.glob("*.json"))
        except Exception:
            return []
