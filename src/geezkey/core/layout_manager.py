"""Layout management operations: activate, create, import, export, and restore."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Iterator

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib

from geezkey.core.config_manager import (
    BUNDLED_DEFAULT_PATH,
    MAX_LAYOUT_FILE_SIZE,
    ConfigManager,
    copy_private_file,
    ensure_private_permissions,
    write_private_json,
)
from geezkey.core.layout_v2 import BUNDLED_V2_PATH, validate_layout_v2
from geezkey.core.validation import validate_layout


@dataclass
class LayoutResult:
    """Result of a layout management operation.

    Can be accessed via attributes (ok, message, warnings) or unpacked as
    a 3-tuple (ok, message, warnings). Evaluates to bool based on ok.
    """

    ok: bool
    message: str = ""
    warnings: list[str] = field(default_factory=list)

    def __iter__(self) -> Iterator[bool | str | list[str]]:
        return iter((self.ok, self.message, self.warnings))

    def __bool__(self) -> bool:
        return self.ok


BUILTIN_LAYOUT_NAMES: frozenset[str] = frozenset({"default", "vowel"})


def is_builtin_layout(name: str | None) -> bool:
    """Return True if layout name corresponds to a built-in default layout."""
    if not isinstance(name, str):
        return False
    clean = name.strip()
    if clean.endswith(".json"):
        clean = clean[:-5]
    return clean in BUILTIN_LAYOUT_NAMES


def get_active_layout(cm: ConfigManager) -> str:
    """Read the currently active layout name from config.json, defaulting to 'default'."""
    try:
        if cm.config_file.is_file():
            with open(cm.config_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict) and "current_layout" in data:
                    clean = cm._resolve_layout_name(data["current_layout"])
                    if clean:
                        return clean
    except Exception:
        pass
    return "default"


def layout_signature(cm: ConfigManager) -> tuple[str, int | None, int | None]:
    """Compute a signature tuple for the active layout and configuration.

    Returns (active_layout_name, config_mtime_ns, layout_mtime_ns).
    Missing or unreadable files yield None for that component.
    Never raises.
    """
    try:
        active_name = get_active_layout(cm)

        config_mtime: int | None = None
        try:
            if cm.config_file.is_file():
                config_mtime = cm.config_file.stat().st_mtime_ns
        except Exception:
            config_mtime = None

        layout_mtime: int | None = None
        try:
            clean_name = cm._resolve_layout_name(active_name)
            if clean_name is not None:
                layout_path = cm.layouts_dir / f"{clean_name}.json"
                if layout_path.is_file():
                    layout_mtime = layout_path.stat().st_mtime_ns
        except Exception:
            layout_mtime = None

        return (active_name, config_mtime, layout_mtime)
    except Exception:
        return ("default", None, None)


def needs_reload(
    old_sig: tuple[object, ...] | None,
    new_sig: tuple[object, ...] | None,
) -> bool:
    """Return True if old_sig differs from new_sig, or if old_sig is None."""
    if old_sig is None:
        return True
    return old_sig != new_sig


def set_active_layout(cm: ConfigManager, name: str) -> LayoutResult:
    """Set the active layout in config.json atomically.

    The layout must exist and pass validation. On failure, config.json remains
    unchanged. Never raises for bad input or file errors.
    """
    clean_name = cm._resolve_layout_name(name)
    if clean_name is None:
        return LayoutResult(
            ok=False, message=f"Invalid or unsafe layout name: {name!r}"
        )

    target_file = cm.layouts_dir / f"{clean_name}.json"
    if not target_file.is_file():
        return LayoutResult(
            ok=False, message=f"Layout '{clean_name}' does not exist"
        )

    # Validate layout file contents
    layout_data, val_res = cm.load_layout(clean_name)
    if not val_res.ok:
        return LayoutResult(
            ok=False,
            message=f"Layout '{clean_name}' failed validation: {'; '.join(val_res.errors)}",
            warnings=val_res.warnings,
        )

    # Read existing config.json to preserve any other keys
    config_data: dict[str, object] = {}
    if cm.config_file.is_file():
        try:
            with open(cm.config_file, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    config_data = loaded
        except Exception as exc:
            return LayoutResult(
                ok=False, message=f"Cannot read existing config.json: {exc}"
            )

    config_data["current_layout"] = clean_name

    # Atomically write config.json (mode 0600)
    try:
        write_private_json(cm.config_file, config_data, dir=cm.config_dir)
        return LayoutResult(
            ok=True,
            message=f"Active layout set to '{clean_name}'",
            warnings=val_res.warnings,
        )
    except Exception as exc:
        return LayoutResult(
            ok=False, message=f"Failed to update config.json: {exc}"
        )


def create_layout(
    cm: ConfigManager, name: str, copy_from: str = "default"
) -> LayoutResult:
    """Create a new layout from a copy of an existing valid layout.

    Refuses if the name already exists or is invalid. Never raises.
    """
    clean_name = cm._resolve_layout_name(name)
    if clean_name is None:
        return LayoutResult(
            ok=False, message=f"Invalid or unsafe layout name: {name!r}"
        )

    target_file = cm.layouts_dir / f"{clean_name}.json"
    if target_file.exists():
        return LayoutResult(
            ok=False, message=f"Layout '{clean_name}' already exists"
        )

    source_clean = cm._resolve_layout_name(copy_from)
    if source_clean is None:
        return LayoutResult(
            ok=False, message=f"Invalid source layout name: {copy_from!r}"
        )

    source_file = cm.layouts_dir / f"{source_clean}.json"
    if not source_file.is_file():
        return LayoutResult(
            ok=False, message=f"Source layout '{source_clean}' does not exist"
        )

    source_data, val_res = cm.load_layout(source_clean)
    if not val_res.ok:
        return LayoutResult(
            ok=False,
            message=f"Source layout '{source_clean}' is invalid: {'; '.join(val_res.errors)}",
        )

    if source_data.get("schema_version") != 2:
        return LayoutResult(
            ok=False,
            message="Cannot copy old-style layout (schema_version 1 is no longer supported)",
        )

    new_data = json.loads(json.dumps(source_data))
    new_data["name"] = clean_name

    save_res = cm.save_layout(clean_name, new_data)
    if not save_res.ok:
        return LayoutResult(
            ok=False,
            message=f"Failed to save layout: {'; '.join(save_res.errors)}",
            warnings=save_res.warnings,
        )

    return LayoutResult(
        ok=True,
        message=f"Created layout '{clean_name}' from '{source_clean}'",
        warnings=save_res.warnings,
    )


def delete_layout(cm: ConfigManager, name: str) -> LayoutResult:
    """Delete a layout by moving it to the system Trash via Gio.File.trash().

    Rules:
    - Only files directly inside ~/.config/geezkey/layouts/ can be deleted.
      Reject names with path separators, "..", an empty name, or a name that
      does not resolve to a .json file inside that folder. Do not follow symlinks
      out of the folder.
    - Refuse to delete the ACTIVE layout (current_layout in config.json).
    - Refuse to delete the built-in default layout.
    - Move the file to the system Trash with Gio.File.trash(). If trashing fails,
      report an error and do NOT delete the file.
    - Return a clear result (deleted, or refused with a reason) that the UI can show.
      Never raise an unhandled exception to the UI.
    """
    clean_name = cm._resolve_layout_name(name)
    if clean_name is None:
        return LayoutResult(
            ok=False, message=f"Invalid or unsafe layout name: {name!r}"
        )

    target_file = cm.layouts_dir / f"{clean_name}.json"

    # Reject symlinks: do not follow symlinks out of the folder
    if target_file.is_symlink():
        return LayoutResult(
            ok=False, message=f"Cannot delete symlinked layout: '{clean_name}'"
        )

    # Ensure target_file resolves strictly within layouts_dir
    try:
        real_target = target_file.resolve()
        real_layouts = cm.layouts_dir.resolve()
        if real_target.parent != real_layouts:
            return LayoutResult(
                ok=False,
                message=f"Target file is outside layouts directory: '{clean_name}'",
            )
    except Exception as exc:
        return LayoutResult(
            ok=False, message=f"Failed to resolve layout path: {exc}"
        )

    if not target_file.is_file():
        return LayoutResult(
            ok=False, message=f"Layout '{clean_name}' does not exist"
        )

    # Refuse to delete the ACTIVE layout (current_layout in config.json)
    active_layout = get_active_layout(cm)
    if clean_name == active_layout:
        return LayoutResult(
            ok=False,
            message="The active layout cannot be deleted. Switch to another layout first.",
        )

    # Refuse to delete the built-in default layout
    if is_builtin_layout(clean_name):
        return LayoutResult(
            ok=False,
            message="Built-in layouts cannot be deleted. Use Restore Default instead.",
        )

    # Move file to system Trash with Gio.File.trash()
    try:
        gfile = Gio.File.new_for_path(str(target_file))
        success = gfile.trash(None)
        if not success:
            return LayoutResult(
                ok=False,
                message=f"Failed to move layout '{clean_name}' to trash",
            )
        return LayoutResult(
            ok=True,
            message=f"Layout '{clean_name}' deleted",
        )
    except GLib.GError as exc:
        return LayoutResult(
            ok=False,
            message=f"Failed to move layout '{clean_name}' to trash: {exc.message}",
        )
    except Exception as exc:
        return LayoutResult(
            ok=False,
            message=f"Failed to move layout '{clean_name}' to trash: {exc}",
        )


def export_layout(
    cm: ConfigManager, name: str, dest_path: Path | str
) -> LayoutResult:
    """Export a layout as UTF-8 JSON to dest_path atomically.

    Does not modify the source layout. Never raises.
    """
    clean_name = cm._resolve_layout_name(name)
    if clean_name is None:
        return LayoutResult(
            ok=False, message=f"Invalid or unsafe layout name: {name!r}"
        )

    source_file = cm.layouts_dir / f"{clean_name}.json"
    if not source_file.is_file():
        return LayoutResult(
            ok=False, message=f"Layout '{clean_name}' does not exist"
        )

    layout_data, val_res = cm.load_layout(clean_name)
    if not val_res.ok:
        return LayoutResult(
            ok=False,
            message=f"Layout '{clean_name}' is invalid: {'; '.join(val_res.errors)}",
            warnings=val_res.warnings,
        )

    dest = Path(dest_path)
    if dest.is_dir():
        dest = dest / f"{clean_name}.json"

    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=dest.parent,
            delete=False,
        ) as temp_file:
            temp_file.write(json.dumps(layout_data, ensure_ascii=False, indent=2) + "\n")
            temp_path = Path(temp_file.name)

        # Retain standard default permissions (respecting umask) for exports
        try:
            cur_umask = os.umask(0)
            os.umask(cur_umask)
            os.chmod(temp_path, 0o666 & ~cur_umask)
        except OSError:
            pass

        os.replace(temp_path, dest)
        return LayoutResult(
            ok=True,
            message=f"Exported layout '{clean_name}' to {dest}",
            warnings=val_res.warnings,
        )
    except Exception as exc:
        return LayoutResult(
            ok=False, message=f"Failed to export layout to {dest}: {exc}"
        )


def import_layout(
    cm: ConfigManager, src_path: Path | str, new_name: str | None = None
) -> LayoutResult:
    """Import a layout JSON file safely.

    Checks file size against 1 MB limit before reading, parses as JSON only,
    validates via validate_layout(), and writes under a safe name.
    If the name already exists, returns a name-collision error without overwriting.
    Returns validator warnings in the result. Never raises.
    """
    src = Path(src_path)
    if not src.is_file():
        return LayoutResult(
            ok=False, message=f"Import source file not found: {src}"
        )

    # Check file size before reading
    try:
        size = src.stat().st_size
        if size > MAX_LAYOUT_FILE_SIZE:
            return LayoutResult(
                ok=False,
                message=f"File size ({size} bytes) exceeds limit of 1 MB",
            )
    except Exception as exc:
        return LayoutResult(
            ok=False, message=f"Cannot inspect source file: {exc}"
        )

    # Determine layout name
    raw_name = new_name if new_name is not None else src.stem
    clean_name = cm._resolve_layout_name(raw_name)
    if clean_name is None:
        return LayoutResult(
            ok=False, message=f"Invalid layout name: {raw_name!r}"
        )

    target_file = cm.layouts_dir / f"{clean_name}.json"
    if target_file.exists():
        return LayoutResult(
            ok=False,
            message=f"Layout '{clean_name}' already exists (name collision)",
        )

    # Parse JSON
    try:
        with open(src, "r", encoding="utf-8") as f:
            data = json.load(f)
    except json.JSONDecodeError as exc:
        return LayoutResult(ok=False, message=f"Invalid JSON: {exc}")
    except Exception as exc:
        return LayoutResult(ok=False, message=f"Failed to read file: {exc}")

    # Validate layout schema and contents
    if not isinstance(data, dict) or data.get("schema_version") != 2:
        return LayoutResult(
            ok=False,
            message="Old-style layouts (schema_version 1) are no longer supported. Please import a vowel layout (schema_version 2).",
        )

    val_res = validate_layout_v2(data)
    if not val_res.ok:
        return LayoutResult(
            ok=False,
            message=f"Layout validation failed: {'; '.join(val_res.errors)}",
            warnings=val_res.warnings,
        )

    # Save to layouts directory
    save_res = cm.save_layout(clean_name, data)
    if not save_res.ok:
        return LayoutResult(
            ok=False,
            message=f"Failed to save imported layout: {'; '.join(save_res.errors)}",
            warnings=save_res.warnings,
        )

    return LayoutResult(
        ok=True,
        message=f"Successfully imported layout '{clean_name}'",
        warnings=val_res.warnings,
    )


def copy_private_backup(src: Path, dst: Path) -> None:
    """Copy src to dst ensuring dst has owner-only mode 0600 from creation, tightening existing.

    Uses os.open with O_CREAT and mode 0o600 followed by fchmod to prevent permission
    races. If dst already exists with wider permissions, it is tightened to 0o600.
    Never follows symlinks.
    """
    copy_private_file(src, dst)


def restore_default_layout(cm: ConfigManager) -> LayoutResult:
    """Restore default.json from bundled default_layout_v2.json atomically.

    Copies existing default.json to default.json.bak (replacing any older .bak)
    with owner-only mode 0600 permissions, then writes the bundled default layout
    atomically. Does not change which layout is active in config.json. Never raises.
    """
    default_path = cm.layouts_dir / "default.json"
    bak_path = cm.layouts_dir / "default.json.bak"

    try:
        cm.layouts_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            if not cm.layouts_dir.is_symlink() and (cm.layouts_dir.stat().st_mode & 0o777) != 0o700:
                cm.layouts_dir.chmod(0o700)
        except OSError:
            pass

        # Tighten existing backup if present
        if bak_path.exists():
            try:
                if not bak_path.is_symlink() and (bak_path.stat().st_mode & 0o777) != 0o600:
                    os.chmod(bak_path, 0o600)
            except OSError:
                pass

        # 1. Backup existing default.json if present (mode 0600)
        if default_path.is_file():
            copy_private_backup(default_path, bak_path)

        # 2. Load bundled default layout
        if BUNDLED_DEFAULT_PATH.is_file():
            with open(BUNDLED_DEFAULT_PATH, "r", encoding="utf-8") as f:
                bundled_content = f.read()
        else:
            fallback_dict = {
                "schema_version": 2,
                "name": "Default",
                "layers": {"base": {}, "shift": {}},
            }
            bundled_content = json.dumps(fallback_dict, ensure_ascii=False, indent=2) + "\n"

        # 3. Write atomically to default.json (mode 0600)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=cm.layouts_dir,
            delete=False,
        ) as temp_file:
            temp_file.write(bundled_content)
            temp_path = Path(temp_file.name)

        try:
            os.chmod(temp_path, 0o600)
        except OSError:
            pass
        os.replace(temp_path, default_path)
        return LayoutResult(
            ok=True,
            message="Default layout restored (backup saved as default.json.bak)",
        )
    except Exception as exc:
        return LayoutResult(
            ok=False, message=f"Failed to restore default layout: {exc}"
        )


def install_bundled_v2_layout(
    config_manager: ConfigManager, name: str = "vowel"
) -> tuple[bool, str]:
    """Install the bundled default_layout_v2.json into the layouts folder under name.

    Refuses to overwrite an existing layout.
    Returns (ok, message).
    """
    clean_name = config_manager._resolve_layout_name(name)
    if clean_name is None:
        return False, f"Invalid or unsafe layout name: {name!r}"

    target_file = config_manager.layouts_dir / f"{clean_name}.json"
    if target_file.exists():
        return False, f"Layout '{clean_name}' already exists"

    if not BUNDLED_V2_PATH.is_file():
        return False, f"Bundled vowel layout file not found: {BUNDLED_V2_PATH}"

    try:
        with open(BUNDLED_V2_PATH, "r", encoding="utf-8") as f:
            content = f.read()

        data = json.loads(content)
        val_res = validate_layout_v2(data)
        if not val_res.ok:
            return False, f"Bundled vowel layout validation failed: {'; '.join(val_res.errors)}"

        config_manager.layouts_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            if not config_manager.layouts_dir.is_symlink() and (config_manager.layouts_dir.stat().st_mode & 0o777) != 0o700:
                config_manager.layouts_dir.chmod(0o700)
        except OSError:
            pass

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=config_manager.layouts_dir,
            delete=False,
        ) as temp_file:
            temp_file.write(content)
            temp_path = Path(temp_file.name)

        try:
            os.chmod(temp_path, 0o600)
        except OSError:
            pass
        os.replace(temp_path, target_file)
        return True, f"Installed vowel layout '{clean_name}'"
    except Exception as exc:
        return False, f"Failed to install layout '{clean_name}': {exc}"


def migrate_to_vowel(cm: ConfigManager) -> tuple[bool, str]:
    """Perform a one-time migration to vowel mode if active layout is not v2.

    If the active layout is v1, missing or invalid, and preferences.migrated_to_vowel
    is not true:
    (1) copy config.json to config.json.pre-vowel.bak if that backup does not exist yet;
    (2) install the bundled v2 layout as "vowel" if no layout with that name exists (never overwrite);
    (3) set current_layout to the v2 layout (prefer "vowel");
    (4) set preferences.migrated_to_vowel = True.

    Runs once only and never touches the user's old layout files.
    Returns (migrated: bool, message: str).
    """
    try:
        cm.ensure_initialized()

        # Tighten existing pre-vowel backup if present with wider permissions
        bak_path = cm.config_dir / "config.json.pre-vowel.bak"
        if bak_path.exists():
            try:
                if (bak_path.stat().st_mode & 0o777) != 0o600:
                    os.chmod(bak_path, 0o600)
            except OSError:
                pass

        # Check preferences
        config_data: dict[str, Any] = {}
        if cm.config_file.is_file():
            try:
                with open(cm.config_file, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict):
                        config_data = loaded
            except Exception:
                pass

        prefs = config_data.get("preferences")
        if isinstance(prefs, dict) and prefs.get("migrated_to_vowel") is True:
            return False, "Already migrated to vowel layout"

        # Check active layout
        active_name = get_active_layout(cm)
        clean_name = cm._resolve_layout_name(active_name)
        active_is_valid_v2 = False

        if clean_name is not None:
            target_file = cm.layouts_dir / f"{clean_name}.json"
            if target_file.is_file():
                try:
                    with open(target_file, "r", encoding="utf-8") as f:
                        ldata = json.load(f)
                    if isinstance(ldata, dict) and ldata.get("schema_version") == 2:
                        val_res = validate_layout_v2(ldata)
                        if val_res.ok:
                            active_is_valid_v2 = True
                except Exception:
                    pass

        if active_is_valid_v2:
            prefs_dict = config_data.setdefault("preferences", {})
            if isinstance(prefs_dict, dict):
                prefs_dict["migrated_to_vowel"] = True
                try:
                    write_private_json(cm.config_file, config_data, dir=cm.config_dir)
                except Exception:
                    pass
            return False, "Active layout is already a vowel layout"

        # 1. Backup config.json if present and backup doesn't exist yet (mode 0600)
        bak_path = cm.config_dir / "config.json.pre-vowel.bak"
        if bak_path.exists():
            try:
                if (bak_path.stat().st_mode & 0o777) != 0o600:
                    os.chmod(bak_path, 0o600)
            except OSError:
                pass
        elif cm.config_file.is_file():
            copy_private_backup(cm.config_file, bak_path)

        # 2. Install bundled v2 layout as "vowel" if not present
        vowel_path = cm.layouts_dir / "vowel.json"
        if not vowel_path.exists():
            install_bundled_v2_layout(cm, name="vowel")

        # 3. Determine target v2 layout (prefer "vowel")
        target_layout = "vowel" if vowel_path.exists() else "default"
        config_data["current_layout"] = target_layout

        # 4. Set preferences.migrated_to_vowel = True
        prefs_dict = config_data.setdefault("preferences", {})
        if not isinstance(prefs_dict, dict):
            prefs_dict = {}
            config_data["preferences"] = prefs_dict
        prefs_dict["migrated_to_vowel"] = True

        # Atomically write config.json (mode 0600)
        write_private_json(cm.config_file, config_data, dir=cm.config_dir)

        return True, f"Migrated to vowel mode ('{target_layout}' layout active)"
    except Exception as exc:
        return False, f"Migration failed: {exc}"


OBSOLETE_PREFERENCE_KEYS: frozenset[str] = frozenset({
    "previous_layout",
})


def tidy_preferences(
    cm: ConfigManager,
    obsolete_keys: set[str] | frozenset[str] | None = None,
) -> bool:
    """Remove known obsolete preference keys from config.json atomically.

    Returns True if any obsolete key was removed and config.json was rewritten;
    False if nothing was removed or if config is missing/invalid. Never raises.
    """
    if obsolete_keys is None:
        target_keys = OBSOLETE_PREFERENCE_KEYS
    else:
        target_keys = frozenset(obsolete_keys)

    try:
        if not cm.config_file.is_file():
            return False

        try:
            with open(cm.config_file, "r", encoding="utf-8") as f:
                config_data = json.load(f)
        except Exception:
            return False

        if not isinstance(config_data, dict):
            return False

        prefs = config_data.get("preferences")
        if not isinstance(prefs, dict):
            return False

        removed_any = False
        for key in target_keys:
            if key in prefs:
                del prefs[key]
                removed_any = True

        if not removed_any:
            return False

        write_private_json(cm.config_file, config_data, dir=cm.config_dir)
        return True
    except Exception:
        return False

