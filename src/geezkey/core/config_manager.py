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


def write_private_json(path: Path, data: Any, dir: Path | None = None) -> None:
    """Atomically write data as JSON with private mode 0600 from creation."""
    target_dir = dir or path.parent
    target_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        if not target_dir.is_symlink() and (target_dir.stat().st_mode & 0o777) != 0o700:
            target_dir.chmod(0o700)
    except OSError:
        pass

    content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=target_dir,
        delete=False,
    ) as tf:
        tf.write(content)
        temp_path = Path(tf.name)

    try:
        os.chmod(temp_path, 0o600)
    except OSError:
        pass
    os.replace(temp_path, path)


def copy_private_file(src: Path, dst: Path) -> None:
    """Copy src to dst ensuring dst has owner-only mode 0600 from creation, tightening existing.

    Uses os.open with O_CREAT and mode 0o600 followed by fchmod to prevent permission
    races. If dst already exists with wider permissions, it is tightened to 0o600.
    Never follows symlinks.
    """
    if dst.is_symlink():
        return

    if dst.exists():
        try:
            if (dst.stat().st_mode & 0o777) != 0o600:
                os.chmod(dst, 0o600)
        except OSError:
            pass

    fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.fchmod(fd, 0o600)
        with open(fd, "wb", closefd=True) as f_dst, open(src, "rb") as f_src:
            shutil.copyfileobj(f_src, f_dst)
    except Exception:
        try:
            os.close(fd)
        except OSError:
            pass
        raise


def ensure_private_permissions(cm: "ConfigManager") -> None:
    """Ensure existing config directories and files of the app are private (0700/0600).

    Best-effort: never follows symlinks, never touches files outside cm.config_dir
    and cm.layouts_dir, and never raises on missing directories or OS errors.
    """
    try:
        config_dir = cm.config_dir
        if config_dir.exists() and not config_dir.is_symlink() and config_dir.is_dir():
            try:
                if (config_dir.stat().st_mode & 0o777) != 0o700:
                    os.chmod(config_dir, 0o700)
            except OSError:
                pass

        layouts_dir = cm.layouts_dir
        if layouts_dir.exists() and not layouts_dir.is_symlink() and layouts_dir.is_dir():
            try:
                if (layouts_dir.stat().st_mode & 0o777) != 0o700:
                    os.chmod(layouts_dir, 0o700)
            except OSError:
                pass

        for candidate in (cm.config_file, config_dir / "config.json.pre-vowel.bak"):
            try:
                if candidate.exists() and not candidate.is_symlink() and candidate.is_file():
                    if (candidate.stat().st_mode & 0o777) != 0o600:
                        os.chmod(candidate, 0o600)
            except OSError:
                pass

        if layouts_dir.exists() and not layouts_dir.is_symlink() and layouts_dir.is_dir():
            try:
                for entry in layouts_dir.iterdir():
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_file() and (entry.name.endswith(".json") or entry.name.endswith(".bak")):
                            if (entry.stat().st_mode & 0o777) != 0o600:
                                os.chmod(entry, 0o600)
                    except OSError:
                        pass
            except OSError:
                pass
    except Exception:
        pass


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
            self.config_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            try:
                if not self.config_dir.is_symlink() and (self.config_dir.stat().st_mode & 0o777) != 0o700:
                    self.config_dir.chmod(0o700)
            except OSError:
                pass

            self.layouts_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            try:
                if not self.layouts_dir.is_symlink() and (self.layouts_dir.stat().st_mode & 0o777) != 0o700:
                    self.layouts_dir.chmod(0o700)
            except OSError:
                pass

            default_target = self.layouts_dir / "default.json"

            if not default_target.exists():
                if BUNDLED_DEFAULT_PATH.exists():
                    copy_private_file(BUNDLED_DEFAULT_PATH, default_target)
                else:
                    write_private_json(
                        default_target, self._load_bundled_default(), dir=self.layouts_dir
                    )

            if not self.config_file.exists():
                minimal_config = {"current_layout": "default"}
                write_private_json(
                    self.config_file, minimal_config, dir=self.config_dir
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
            self.layouts_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            try:
                if not self.layouts_dir.is_symlink() and (self.layouts_dir.stat().st_mode & 0o777) != 0o700:
                    self.layouts_dir.chmod(0o700)
            except OSError:
                pass
            target_path = self.layouts_dir / f"{clean_name}.json"

            write_private_json(target_path, data, dir=self.layouts_dir)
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
