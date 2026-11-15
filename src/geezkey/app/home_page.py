"""Home page view and layout management UI for GeezKey."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
from typing import Any, Callable, Sequence

import gi

gi.require_version("Gtk", "4.0")
try:
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    HAS_ADW = True
except (ValueError, ImportError):
    HAS_ADW = False

from gi.repository import Gio, Gtk

from geezkey.app.preferences_page import load_preferences, save_preference
from geezkey.core.compose_settings import typing_mode_state
from geezkey.core.config_manager import ConfigManager
from geezkey.core.layout_manager import (
    create_layout,
    export_layout,
    get_active_layout,
    import_layout,
    install_bundled_v2_layout,
    restore_default_layout,
    set_active_layout,
)
from geezkey.services.input_source_service import (
    find_component_xml,
    format_component_status,
    get_current_mode_label,
    get_input_sources_settings,
)


def validate_dialog_layout_name(name: Any) -> tuple[bool, str]:
    """Validate a layout name entered in a dialog.

    Returns (is_valid, cleaned_name_or_error_message). Pure function.
    """
    if not isinstance(name, str):
        return False, "Layout name must be a string."
    cleaned = name.strip()
    if cleaned.endswith(".json"):
        cleaned = cleaned[:-5]
    if not cleaned:
        return False, "Layout name cannot be empty."
    if len(cleaned) > 64:
        return False, "Layout name cannot exceed 64 characters."
    if "/" in cleaned or "\\" in cleaned or "\x00" in cleaned or ".." in cleaned:
        return False, "Layout name cannot contain slashes or path traversal."
    return True, cleaned


def build_layout_row_models(
    available_layouts: Sequence[str], active_key: str
) -> list[dict[str, Any]]:
    """Build row descriptor dicts for the Available Layouts list. Pure function."""
    return [
        {
            "name": layout_name,
            "is_active": (layout_name == active_key),
        }
        for layout_name in available_layouts
    ]


def format_import_result_message(
    result_ok: bool,
    layout_name: str,
    warnings: list[str] | None = None,
    error_message: str = "",
) -> str:
    """Format an import result into a user-facing message. Pure function."""
    if not result_ok:
        return error_message or f"Failed to import layout '{layout_name}'."
    if warnings:
        return f"Imported '{layout_name}' with warnings: {'; '.join(warnings)}"
    return f"Successfully imported layout '{layout_name}'."


def check_ibus_engine_registered(ibus_list_engine_output: str | None = None) -> bool:
    """Check if 'geezkey' is in ibus list-engine output.

    If output string is None, executes 'ibus list-engine'.
    """
    if ibus_list_engine_output is None:
        try:
            res = subprocess.run(
                ["ibus", "list-engine"],
                capture_output=True,
                text=True,
                timeout=2,
            )
            ibus_list_engine_output = res.stdout
        except Exception:
            return False
    return "geezkey" in ibus_list_engine_output.lower()


def check_ibus_component_installed(
    component_path: Path | None = None,
    search_dirs: Sequence[Path | str] | None = None,
) -> bool:
    """Check whether the IBus component XML file exists."""
    if component_path is not None:
        return component_path.is_file()
    return find_component_xml(search_dirs) is not None


def get_active_layout_key(config_manager: ConfigManager) -> str:
    """Read the active layout key from config.json, defaulting to 'default'."""
    return get_active_layout(config_manager)


def get_layout_infos(config_manager: ConfigManager) -> list[dict[str, Any]]:
    """Return layout descriptor list with name and schema_version."""
    infos: list[dict[str, Any]] = []
    for name in config_manager.list_layouts():
        data, _ = config_manager.load_layout(name)
        schema_ver = data.get("schema_version", 1) if isinstance(data, dict) else 1
        infos.append({"name": name, "schema_version": schema_ver})
    return infos


def get_home_page_data(
    config_manager: ConfigManager,
    component_path: Path | None = None,
    component_search_dirs: Sequence[Path | str] | None = None,
    ibus_output: str | None = None,
    input_mode: str = "(not yet implemented)",
) -> dict[str, Any]:
    """Gather read-only status data for the home page.

    Pure data-gathering function testable without GTK display.
    """
    config_manager.ensure_initialized()
    active_key = get_active_layout_key(config_manager)
    layout_data, _ = config_manager.load_layout(active_key)
    active_name = layout_data.get("name", active_key)
    available_layouts = config_manager.list_layouts()
    layout_infos = get_layout_infos(config_manager)
    prefs = load_preferences(config_manager)
    prev_name = prefs.get("previous_layout", "default")
    t_state = typing_mode_state(layout_infos, active_key, prev_name)

    if component_path is not None:
        found_comp = component_path if component_path.is_file() else None
        component_installed = bool(found_comp)
        comp_status_text = (
            f"Installed ({component_path})"
            if component_installed
            else f"Not installed (searched: {component_path})"
        )
    else:
        found_comp = find_component_xml(component_search_dirs)
        component_installed = bool(found_comp)
        comp_status_text = format_component_status(found_comp, component_search_dirs)

    engine_registered = check_ibus_engine_registered(ibus_output)

    return {
        "input_mode": input_mode,
        "active_layout_key": active_key,
        "active_layout_name": active_name,
        "available_layouts": available_layouts,
        "component_installed": component_installed,
        "component_path": found_comp,
        "component_status_text": comp_status_text,
        "engine_registered": engine_registered,
        "typing_mode_label": t_state.mode_label,
        "typing_mode_button": t_state.button_label,
        "typing_mode_action": t_state.action,
        "typing_mode_target": t_state.target_layout,
    }


if HAS_ADW:

    class HomePage(Adw.PreferencesPage):
        """Home page view and layout management using Libadwaita."""

        def __init__(
            self,
            config_manager: ConfigManager,
            component_path: Path | None = None,
            component_search_dirs: Sequence[Path | str] | None = None,
            ibus_output: str | None = None,
            settings: Any | None = None,
            on_layout_changed: Callable[[str], None] | None = None,
            **kwargs: Any,
        ) -> None:
            super().__init__(**kwargs)
            self.set_title("Home")
            self.config_manager = config_manager
            self.component_path = component_path
            self.component_search_dirs = component_search_dirs
            self.ibus_output = ibus_output
            self.on_layout_changed = on_layout_changed
            self._settings = (
                settings if settings is not None else get_input_sources_settings()
            )
            self._settings_handler_id: int | None = None
            self._layout_rows: list[Adw.ActionRow] = []

            self._build_ui()
            self._setup_settings_listener()

        def _setup_settings_listener(self) -> None:
            if self._settings is not None:
                self._settings_handler_id = self._settings.connect(
                    "changed::mru-sources",
                    self._on_mru_sources_changed,
                )

        def _on_mru_sources_changed(self, settings: Any, key: str) -> None:
            if hasattr(self, "mode_row"):
                self.mode_row.set_subtitle(get_current_mode_label(self._settings))

        def cleanup(self) -> None:
            """Disconnect settings signal listener if connected."""
            if self._settings is not None and self._settings_handler_id is not None:
                self._settings.disconnect(self._settings_handler_id)
                self._settings_handler_id = None

        def _build_ui(self) -> None:
            data = get_home_page_data(
                self.config_manager,
                component_path=self.component_path,
                component_search_dirs=self.component_search_dirs,
                ibus_output=self.ibus_output,
            )

            # 1. Status Group
            status_group = Adw.PreferencesGroup(title="Status")

            # Input Mode row
            mode_text = get_current_mode_label(self._settings)
            self.mode_row = Adw.ActionRow(
                title="Input Mode",
                subtitle=mode_text,
            )
            status_group.add(self.mode_row)

            # Active Layout row
            self.active_row = Adw.ActionRow(
                title="Active Layout",
                subtitle=data["active_layout_key"],
            )
            status_group.add(self.active_row)

            # Typing mode row
            self.typing_mode_row = Adw.ActionRow(
                title="Typing mode",
                subtitle=data.get("typing_mode_label", "Direct mode (one key, one letter)"),
            )
            self.typing_mode_btn = Gtk.Button(
                label=data.get("typing_mode_button", "Install vowel mode")
            )
            self.typing_mode_btn.connect("clicked", lambda _: self._on_typing_mode_clicked())
            self.typing_mode_row.add_suffix(self.typing_mode_btn)
            status_group.add(self.typing_mode_row)

            self.add(status_group)

            # 2. Available Layouts Group
            self.layouts_group = Adw.PreferencesGroup(
                title="Available Layouts",
                description="Layouts installed in configuration directory",
            )

            # Group action buttons
            header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            btn_new = Gtk.Button(label="New...")
            btn_new.connect("clicked", lambda _: self._on_new_layout_clicked())
            btn_import = Gtk.Button(label="Import...")
            btn_import.connect("clicked", lambda _: self._on_import_clicked())
            btn_restore = Gtk.Button(label="Restore Default")
            btn_restore.connect("clicked", lambda _: self._on_restore_default_clicked())

            header_box.append(btn_new)
            header_box.append(btn_import)
            header_box.append(btn_restore)
            self.layouts_group.set_header_suffix(header_box)

            # Status message row for layout actions
            self.status_row = Adw.ActionRow(title="", visible=False)
            self.layouts_group.add(self.status_row)

            # Build layout rows
            self._rebuild_layout_rows(data["available_layouts"], data["active_layout_key"])
            self.add(self.layouts_group)

            # 3. IBus Integration Group
            ibus_group = Adw.PreferencesGroup(
                title="IBus Configuration Status",
                description="System integration and component registration",
            )

            comp_row = Adw.ActionRow(
                title="Component XML",
                subtitle=data["component_status_text"],
            )
            ibus_group.add(comp_row)

            eng_status = (
                "Registered (found in ibus list-engine)"
                if data["engine_registered"]
                else "Not registered (missing from ibus list-engine)"
            )
            eng_row = Adw.ActionRow(
                title="Engine Registration",
                subtitle=eng_status,
            )
            ibus_group.add(eng_row)
            self.add(ibus_group)

        def _rebuild_layout_rows(self, layouts: Sequence[str], active_key: str) -> None:
            for row in self._layout_rows:
                self.layouts_group.remove(row)
            self._layout_rows.clear()

            models = build_layout_row_models(layouts, active_key)
            if models:
                for model in models:
                    layout_name = model["name"]
                    is_active = model["is_active"]
                    row = Adw.ActionRow(title=layout_name)

                    if is_active:
                        badge = Gtk.Label(label="Active")
                        badge.add_css_class("accent")
                        badge.add_css_class("dim-label")
                        row.add_suffix(badge)
                    else:
                        btn_set_active = Gtk.Button(label="Set Active")
                        btn_set_active.connect(
                            "clicked",
                            lambda _, name=layout_name: self._on_set_active_clicked(name),
                        )
                        row.add_suffix(btn_set_active)

                    btn_export = Gtk.Button(label="Export...")
                    btn_export.connect(
                        "clicked",
                        lambda _, name=layout_name: self._on_export_clicked(name),
                    )
                    row.add_suffix(btn_export)

                    self.layouts_group.add(row)
                    self._layout_rows.append(row)
            else:
                empty_row = Adw.ActionRow(title="No layouts found")
                self.layouts_group.add(empty_row)
                self._layout_rows.append(empty_row)

        def set_status_message(self, message: str, is_error: bool = False) -> None:
            """Display a feedback message in the layouts status row."""
            if hasattr(self, "status_row"):
                self.status_row.set_title(message)
                self.status_row.set_visible(bool(message))

        def refresh_layouts_list(self) -> None:
            """Refresh the available layouts list and active layout display."""
            active_key = get_active_layout_key(self.config_manager)

            if hasattr(self, "active_row"):
                self.active_row.set_subtitle(active_key)
            if hasattr(self, "typing_mode_row"):
                self._update_typing_mode_row()

            available = self.config_manager.list_layouts()
            self._rebuild_layout_rows(available, active_key)

        def _update_typing_mode_row(self) -> None:
            active_key = get_active_layout_key(self.config_manager)
            layout_infos = get_layout_infos(self.config_manager)
            prefs = load_preferences(self.config_manager)
            prev_name = prefs.get("previous_layout", "default")
            t_state = typing_mode_state(layout_infos, active_key, prev_name)
            if hasattr(self, "typing_mode_row"):
                self.typing_mode_row.set_subtitle(t_state.mode_label)
            if hasattr(self, "typing_mode_btn"):
                self.typing_mode_btn.set_label(t_state.button_label)

        def _on_typing_mode_clicked(self) -> None:
            active_key = get_active_layout_key(self.config_manager)
            layout_infos = get_layout_infos(self.config_manager)
            prefs = load_preferences(self.config_manager)
            prev_name = prefs.get("previous_layout", "default")
            t_state = typing_mode_state(layout_infos, active_key, prev_name)

            if t_state.action == "install":
                ok, msg = install_bundled_v2_layout(self.config_manager, name="vowel")
                if not ok:
                    self.set_status_message(msg, is_error=True)
                    return
                save_preference(self.config_manager, "previous_layout", active_key)
                res = set_active_layout(self.config_manager, "vowel")
                if res.ok:
                    self.set_status_message("Installed vowel layout and set active to 'vowel'.", is_error=False)
                    self.refresh_layouts_list()
                    if self.on_layout_changed:
                        self.on_layout_changed("vowel")
                else:
                    self.set_status_message(res.message, is_error=True)

            elif t_state.action == "use":
                target = t_state.target_layout
                save_preference(self.config_manager, "previous_layout", active_key)
                res = set_active_layout(self.config_manager, target)
                if res.ok:
                    self.set_status_message(f"Switched to vowel mode ('{target}').", is_error=False)
                    self.refresh_layouts_list()
                    if self.on_layout_changed:
                        self.on_layout_changed(target)
                else:
                    self.set_status_message(res.message, is_error=True)

            elif t_state.action == "back":
                target = t_state.target_layout
                res = set_active_layout(self.config_manager, target)
                if res.ok:
                    self.set_status_message(f"Switched to direct mode ('{target}').", is_error=False)
                    self.refresh_layouts_list()
                    if self.on_layout_changed:
                        self.on_layout_changed(target)
                else:
                    self.set_status_message(res.message, is_error=True)

        def _on_set_active_clicked(self, name: str) -> None:
            res = set_active_layout(self.config_manager, name)
            if res.ok:
                self.set_status_message(f"Active layout set to '{name}'.", is_error=False)
                self.refresh_layouts_list()
                if self.on_layout_changed:
                    self.on_layout_changed(name)
            else:
                self.set_status_message(res.message, is_error=True)

        def _on_new_layout_clicked(self) -> None:
            parent = self.get_root() if hasattr(self, "get_root") else None
            win = parent if isinstance(parent, Gtk.Window) else None

            if hasattr(Adw, "AlertDialog"):
                dialog = Adw.AlertDialog(
                    heading="New Layout",
                    body="Enter a name for the new layout (copied from active layout):",
                )
                entry = Gtk.Entry(placeholder_text="Layout name")
                dialog.set_extra_child(entry)
                dialog.add_response("cancel", "Cancel")
                dialog.add_response("create", "Create")
                dialog.set_response_appearance("create", Adw.ResponseAppearance.SUGGESTED)
                dialog.set_default_response("create")
                dialog.set_close_response("cancel")

                def on_response(_d: Any, response: str) -> None:
                    if response == "create":
                        self._perform_create_layout(entry.get_text())

                dialog.connect("response", on_response)
                dialog.present(win)
            else:
                self._show_text_entry_dialog(
                    title="New Layout",
                    prompt="Enter a name for the new layout:",
                    on_confirm=self._perform_create_layout,
                    parent=win,
                )

        def _perform_create_layout(self, raw_name: str) -> None:
            valid, clean_or_err = validate_dialog_layout_name(raw_name)
            if not valid:
                self.set_status_message(clean_or_err, is_error=True)
                return

            active_key = get_active_layout_key(self.config_manager)
            res = create_layout(self.config_manager, clean_or_err, copy_from=active_key)
            if res.ok:
                self.set_status_message(f"Created layout '{clean_or_err}'.", is_error=False)
                self.refresh_layouts_list()
            else:
                self.set_status_message(res.message, is_error=True)

        def _on_export_clicked(self, name: str) -> None:
            parent = self.get_root() if hasattr(self, "get_root") else None
            win = parent if isinstance(parent, Gtk.Window) else None

            if hasattr(Gtk, "FileDialog"):
                fd = Gtk.FileDialog(
                    title=f"Export Layout '{name}'",
                    initial_name=f"{name}.json",
                )

                def on_save_finish(dialog: Gtk.FileDialog, result: Any) -> None:
                    try:
                        gfile = dialog.save_finish(result)
                        if gfile:
                            path = gfile.get_path()
                            if path:
                                self._perform_export(name, Path(path))
                    except Exception:
                        pass

                fd.save(win, None, on_save_finish)
            elif hasattr(Gtk, "FileChooserNative"):
                native = Gtk.FileChooserNative.new(
                    f"Export Layout '{name}'",
                    win,
                    Gtk.FileChooserAction.SAVE,
                    "_Save",
                    "_Cancel",
                )
                native.set_current_name(f"{name}.json")

                def on_native_response(dialog: Any, response_id: int) -> None:
                    if response_id == Gtk.ResponseType.ACCEPT:
                        gfile = dialog.get_file()
                        if gfile and gfile.get_path():
                            self._perform_export(name, Path(gfile.get_path()))
                    dialog.destroy()

                native.connect("response", on_native_response)
                native.show()

        def _perform_export(self, name: str, dest_path: Path) -> None:
            res = export_layout(self.config_manager, name, dest_path)
            if res.ok:
                self.set_status_message(f"Exported layout '{name}' to {dest_path.name}.", is_error=False)
            else:
                self.set_status_message(res.message, is_error=True)

        def _on_import_clicked(self) -> None:
            parent = self.get_root() if hasattr(self, "get_root") else None
            win = parent if isinstance(parent, Gtk.Window) else None

            if hasattr(Gtk, "FileDialog"):
                fd = Gtk.FileDialog(title="Import Layout")
                filter_json = Gtk.FileFilter()
                filter_json.set_name("JSON Files (*.json)")
                filter_json.add_pattern("*.json")
                filters = Gio.ListStore.new(Gtk.FileFilter)
                filters.append(filter_json)
                fd.set_filters(filters)
                fd.set_default_filter(filter_json)

                def on_open_finish(dialog: Gtk.FileDialog, result: Any) -> None:
                    try:
                        gfile = dialog.open_finish(result)
                        if gfile:
                            path = gfile.get_path()
                            if path:
                                self._perform_import(Path(path))
                    except Exception:
                        pass

                fd.open(win, None, on_open_finish)
            elif hasattr(Gtk, "FileChooserNative"):
                native = Gtk.FileChooserNative.new(
                    "Import Layout",
                    win,
                    Gtk.FileChooserAction.OPEN,
                    "_Open",
                    "_Cancel",
                )
                filter_json = Gtk.FileFilter()
                filter_json.set_name("JSON Files (*.json)")
                filter_json.add_pattern("*.json")
                native.add_filter(filter_json)

                def on_native_response(dialog: Any, response_id: int) -> None:
                    if response_id == Gtk.ResponseType.ACCEPT:
                        gfile = dialog.get_file()
                        if gfile and gfile.get_path():
                            self._perform_import(Path(gfile.get_path()))
                    dialog.destroy()

                native.connect("response", on_native_response)
                native.show()

        def _perform_import(self, src_path: Path, new_name: str | None = None) -> None:
            res = import_layout(self.config_manager, src_path, new_name=new_name)
            name = new_name or src_path.stem
            if res.ok:
                msg = format_import_result_message(True, name, warnings=res.warnings)
                self.set_status_message(msg, is_error=False)
                self.refresh_layouts_list()
                active_key = get_active_layout_key(self.config_manager)
                if name == active_key and self.on_layout_changed:
                    self.on_layout_changed(name)
            else:
                if "already exists" in res.message.lower() or "collision" in res.message.lower():
                    self._prompt_import_name_collision(src_path)
                else:
                    self.set_status_message(res.message, is_error=True)

        def _prompt_import_name_collision(self, src_path: Path) -> None:
            parent = self.get_root() if hasattr(self, "get_root") else None
            win = parent if isinstance(parent, Gtk.Window) else None

            if hasattr(Adw, "AlertDialog"):
                dialog = Adw.AlertDialog(
                    heading="Name Collision",
                    body=f"Layout '{src_path.stem}' already exists. Enter a different name:",
                )
                entry = Gtk.Entry(placeholder_text="New layout name")
                dialog.set_extra_child(entry)
                dialog.add_response("cancel", "Cancel")
                dialog.add_response("import", "Import")
                dialog.set_response_appearance("import", Adw.ResponseAppearance.SUGGESTED)
                dialog.set_default_response("import")
                dialog.set_close_response("cancel")

                def on_resp(_d: Any, response: str) -> None:
                    if response == "import":
                        valid, clean = validate_dialog_layout_name(entry.get_text())
                        if valid:
                            self._perform_import(src_path, new_name=clean)
                        else:
                            self.set_status_message(clean, is_error=True)

                dialog.connect("response", on_resp)
                dialog.present(win)
            else:
                self._show_text_entry_dialog(
                    title="Name Collision",
                    prompt=f"Layout '{src_path.stem}' already exists. Enter a different name:",
                    on_confirm=lambda name: self._perform_import(src_path, new_name=name),
                    parent=win,
                )

        def _on_restore_default_clicked(self) -> None:
            parent = self.get_root() if hasattr(self, "get_root") else None
            win = parent if isinstance(parent, Gtk.Window) else None

            body_text = (
                "default.json will be reset to the bundled default layout. "
                "The existing default.json will be saved as default.json.bak."
            )

            if hasattr(Adw, "AlertDialog"):
                dialog = Adw.AlertDialog(
                    heading="Restore Default Layout?",
                    body=body_text,
                )
                dialog.add_response("cancel", "Cancel")
                dialog.add_response("restore", "Restore Default")
                dialog.set_response_appearance("restore", Adw.ResponseAppearance.DESTRUCTIVE)
                dialog.set_default_response("cancel")
                dialog.set_close_response("cancel")

                def on_response(_d: Any, response: str) -> None:
                    if response == "restore":
                        self._perform_restore_default()

                dialog.connect("response", on_response)
                dialog.present(win)
            elif hasattr(Gtk, "AlertDialog"):
                alert = Gtk.AlertDialog(
                    message="Restore Default Layout?",
                    detail=body_text,
                    buttons=["Cancel", "Restore Default"],
                    cancel_button=0,
                    default_button=1,
                )

                def on_alert_finish(dialog: Gtk.AlertDialog, result: Any) -> None:
                    try:
                        if dialog.choose_finish(result) == 1:
                            self._perform_restore_default()
                    except Exception:
                        pass

                alert.choose(win, None, on_alert_finish)
            else:
                self._perform_restore_default()

        def _perform_restore_default(self) -> None:
            res = restore_default_layout(self.config_manager)
            if res.ok:
                self.set_status_message(res.message, is_error=False)
                self.refresh_layouts_list()
                active_key = get_active_layout_key(self.config_manager)
                if active_key == "default" and self.on_layout_changed:
                    self.on_layout_changed("default")
            else:
                self.set_status_message(res.message, is_error=True)

        def _show_text_entry_dialog(
            self,
            title: str,
            prompt: str,
            on_confirm: Callable[[str], None],
            parent: Gtk.Window | None = None,
        ) -> None:
            dialog = Gtk.Window(title=title, modal=True, transient_for=parent)
            dialog.set_default_size(360, 160)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_margin_top(16)
            box.set_margin_bottom(16)
            box.set_margin_start(16)
            box.set_margin_end(16)

            label = Gtk.Label(label=prompt, halign=Gtk.Align.START)
            box.append(label)

            entry = Gtk.Entry()
            box.append(entry)

            btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            btn_box.set_halign(Gtk.Align.END)

            cancel_btn = Gtk.Button(label="Cancel")
            cancel_btn.connect("clicked", lambda _: dialog.close())
            btn_box.append(cancel_btn)

            ok_btn = Gtk.Button(label="OK")

            def on_ok(_: Any) -> None:
                val = entry.get_text()
                dialog.close()
                on_confirm(val)

            ok_btn.connect("clicked", on_ok)
            btn_box.append(ok_btn)

            box.append(btn_box)
            dialog.set_child(box)
            dialog.present()

else:

    class HomePage(Gtk.Box):
        """Home page view and layout management using plain GTK 4."""

        def __init__(
            self,
            config_manager: ConfigManager,
            component_path: Path | None = None,
            component_search_dirs: Sequence[Path | str] | None = None,
            ibus_output: str | None = None,
            settings: Any | None = None,
            on_layout_changed: Callable[[str], None] | None = None,
            **kwargs: Any,
        ) -> None:
            super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=16, **kwargs)
            self.set_margin_top(24)
            self.set_margin_bottom(24)
            self.set_margin_start(24)
            self.set_margin_end(24)

            self.config_manager = config_manager
            self.component_path = component_path
            self.component_search_dirs = component_search_dirs
            self.ibus_output = ibus_output
            self.on_layout_changed = on_layout_changed
            self._settings = (
                settings if settings is not None else get_input_sources_settings()
            )
            self._settings_handler_id: int | None = None
            self._layout_rows: list[Gtk.Widget] = []

            self._build_ui()
            self._setup_settings_listener()

        def _setup_settings_listener(self) -> None:
            if self._settings is not None:
                self._settings_handler_id = self._settings.connect(
                    "changed::mru-sources",
                    self._on_mru_sources_changed,
                )

        def _on_mru_sources_changed(self, settings: Any, key: str) -> None:
            if hasattr(self, "mode_label"):
                mode_text = get_current_mode_label(self._settings)
                self.mode_label.set_text(f"Input Mode: {mode_text}")

        def cleanup(self) -> None:
            """Disconnect settings signal listener if connected."""
            if self._settings is not None and self._settings_handler_id is not None:
                self._settings.disconnect(self._settings_handler_id)
                self._settings_handler_id = None

        def _build_ui(self) -> None:
            data = get_home_page_data(
                self.config_manager,
                component_path=self.component_path,
                component_search_dirs=self.component_search_dirs,
                ibus_output=self.ibus_output,
            )

            title_label = Gtk.Label(label="GeezKey Overview")
            title_label.add_css_class("title-1")
            title_label.set_halign(Gtk.Align.START)
            self.append(title_label)

            # Status section
            mode_text = get_current_mode_label(self._settings)
            self.mode_label = Gtk.Label(
                label=f"Input Mode: {mode_text}",
                halign=Gtk.Align.START,
            )
            self.append(self.mode_label)

            self.active_label = Gtk.Label(
                label=f"Active Layout: {data['active_layout_key']}",
                halign=Gtk.Align.START,
            )
            self.append(self.active_label)

            # Typing mode label (plain Gtk fallback)
            self.typing_mode_label = Gtk.Label(
                label=f"Typing mode: {data.get('typing_mode_label', 'Direct mode (one key, one letter)')}",
                halign=Gtk.Align.START,
            )
            self.append(self.typing_mode_label)

            # Available layouts header & action buttons
            layouts_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            lbl = Gtk.Label(label="Available Layouts", halign=Gtk.Align.START, hexpand=True)
            lbl.add_css_class("title-3")
            layouts_header.append(lbl)

            btn_new = Gtk.Button(label="New...")
            btn_new.connect("clicked", lambda _: self._on_new_layout_clicked())
            btn_import = Gtk.Button(label="Import...")
            btn_import.connect("clicked", lambda _: self._on_import_clicked())
            btn_restore = Gtk.Button(label="Restore Default")
            btn_restore.connect("clicked", lambda _: self._on_restore_default_clicked())

            layouts_header.append(btn_new)
            layouts_header.append(btn_import)
            layouts_header.append(btn_restore)
            self.append(layouts_header)

            # Status message label
            self.status_label = Gtk.Label(label="", halign=Gtk.Align.START, visible=False)
            self.append(self.status_label)

            # Layouts list container
            self.layouts_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            self._rebuild_layout_rows(data["available_layouts"], data["active_layout_key"])
            self.append(self.layouts_box)

            # IBus Status
            comp_label = Gtk.Label(
                label=f"IBus Component XML: {data['component_status_text']}",
                halign=Gtk.Align.START,
            )
            self.append(comp_label)

            eng_str = "Registered" if data["engine_registered"] else "Not registered"
            eng_label = Gtk.Label(
                label=f"IBus Engine: {eng_str}",
                halign=Gtk.Align.START,
            )
            self.append(eng_label)

        def _rebuild_layout_rows(self, layouts: Sequence[str], active_key: str) -> None:
            for row in self._layout_rows:
                self.layouts_box.remove(row)
            self._layout_rows.clear()

            models = build_layout_row_models(layouts, active_key)
            if models:
                for model in models:
                    layout_name = model["name"]
                    is_active = model["is_active"]

                    row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                    lbl = Gtk.Label(label=layout_name, halign=Gtk.Align.START, hexpand=True)
                    row_box.append(lbl)

                    if is_active:
                        badge = Gtk.Label(label="Active")
                        badge.add_css_class("accent")
                        badge.add_css_class("dim-label")
                        row_box.append(badge)
                    else:
                        btn_set_active = Gtk.Button(label="Set Active")
                        btn_set_active.connect(
                            "clicked",
                            lambda _, name=layout_name: self._on_set_active_clicked(name),
                        )
                        row_box.append(btn_set_active)

                    btn_export = Gtk.Button(label="Export...")
                    btn_export.connect(
                        "clicked",
                        lambda _, name=layout_name: self._on_export_clicked(name),
                    )
                    row_box.append(btn_export)

                    self.layouts_box.append(row_box)
                    self._layout_rows.append(row_box)
            else:
                empty_lbl = Gtk.Label(label="No layouts found", halign=Gtk.Align.START)
                self.layouts_box.append(empty_lbl)
                self._layout_rows.append(empty_lbl)

        def set_status_message(self, message: str, is_error: bool = False) -> None:
            if hasattr(self, "status_label"):
                self.status_label.set_text(message)
                self.status_label.set_visible(bool(message))

        def refresh_layouts_list(self) -> None:
            active_key = get_active_layout_key(self.config_manager)

            if hasattr(self, "active_label"):
                self.active_label.set_text(f"Active Layout: {active_key}")

            if hasattr(self, "typing_mode_label"):
                layout_infos = get_layout_infos(self.config_manager)
                prefs = load_preferences(self.config_manager)
                prev_name = prefs.get("previous_layout", "default")
                t_state = typing_mode_state(layout_infos, active_key, prev_name)
                self.typing_mode_label.set_text(f"Typing mode: {t_state.mode_label}")

            available = self.config_manager.list_layouts()
            self._rebuild_layout_rows(available, active_key)

        def _on_set_active_clicked(self, name: str) -> None:
            res = set_active_layout(self.config_manager, name)
            if res.ok:
                self.set_status_message(f"Active layout set to '{name}'.", is_error=False)
                self.refresh_layouts_list()
                if self.on_layout_changed:
                    self.on_layout_changed(name)
            else:
                self.set_status_message(res.message, is_error=True)

        def _on_new_layout_clicked(self) -> None:
            parent = self.get_root() if hasattr(self, "get_root") else None
            win = parent if isinstance(parent, Gtk.Window) else None
            self._show_text_entry_dialog(
                title="New Layout",
                prompt="Enter a name for the new layout:",
                on_confirm=self._perform_create_layout,
                parent=win,
            )

        def _perform_create_layout(self, raw_name: str) -> None:
            valid, clean_or_err = validate_dialog_layout_name(raw_name)
            if not valid:
                self.set_status_message(clean_or_err, is_error=True)
                return

            active_key = get_active_layout_key(self.config_manager)
            res = create_layout(self.config_manager, clean_or_err, copy_from=active_key)
            if res.ok:
                self.set_status_message(f"Created layout '{clean_or_err}'.", is_error=False)
                self.refresh_layouts_list()
            else:
                self.set_status_message(res.message, is_error=True)

        def _on_export_clicked(self, name: str) -> None:
            parent = self.get_root() if hasattr(self, "get_root") else None
            win = parent if isinstance(parent, Gtk.Window) else None

            if hasattr(Gtk, "FileDialog"):
                fd = Gtk.FileDialog(
                    title=f"Export Layout '{name}'",
                    initial_name=f"{name}.json",
                )

                def on_save_finish(dialog: Gtk.FileDialog, result: Any) -> None:
                    try:
                        gfile = dialog.save_finish(result)
                        if gfile:
                            path = gfile.get_path()
                            if path:
                                self._perform_export(name, Path(path))
                    except Exception:
                        pass

                fd.save(win, None, on_save_finish)
            elif hasattr(Gtk, "FileChooserNative"):
                native = Gtk.FileChooserNative.new(
                    f"Export Layout '{name}'",
                    win,
                    Gtk.FileChooserAction.SAVE,
                    "_Save",
                    "_Cancel",
                )
                native.set_current_name(f"{name}.json")

                def on_native_response(dialog: Any, response_id: int) -> None:
                    if response_id == Gtk.ResponseType.ACCEPT:
                        gfile = dialog.get_file()
                        if gfile and gfile.get_path():
                            self._perform_export(name, Path(gfile.get_path()))
                    dialog.destroy()

                native.connect("response", on_native_response)
                native.show()

        def _perform_export(self, name: str, dest_path: Path) -> None:
            res = export_layout(self.config_manager, name, dest_path)
            if res.ok:
                self.set_status_message(f"Exported layout '{name}' to {dest_path.name}.", is_error=False)
            else:
                self.set_status_message(res.message, is_error=True)

        def _on_import_clicked(self) -> None:
            parent = self.get_root() if hasattr(self, "get_root") else None
            win = parent if isinstance(parent, Gtk.Window) else None

            if hasattr(Gtk, "FileDialog"):
                fd = Gtk.FileDialog(title="Import Layout")
                filter_json = Gtk.FileFilter()
                filter_json.set_name("JSON Files (*.json)")
                filter_json.add_pattern("*.json")
                filters = Gio.ListStore.new(Gtk.FileFilter)
                filters.append(filter_json)
                fd.set_filters(filters)
                fd.set_default_filter(filter_json)

                def on_open_finish(dialog: Gtk.FileDialog, result: Any) -> None:
                    try:
                        gfile = dialog.open_finish(result)
                        if gfile:
                            path = gfile.get_path()
                            if path:
                                self._perform_import(Path(path))
                    except Exception:
                        pass

                fd.open(win, None, on_open_finish)
            elif hasattr(Gtk, "FileChooserNative"):
                native = Gtk.FileChooserNative.new(
                    "Import Layout",
                    win,
                    Gtk.FileChooserAction.OPEN,
                    "_Open",
                    "_Cancel",
                )
                filter_json = Gtk.FileFilter()
                filter_json.set_name("JSON Files (*.json)")
                filter_json.add_pattern("*.json")
                native.add_filter(filter_json)

                def on_native_response(dialog: Any, response_id: int) -> None:
                    if response_id == Gtk.ResponseType.ACCEPT:
                        gfile = dialog.get_file()
                        if gfile and gfile.get_path():
                            self._perform_import(Path(gfile.get_path()))
                    dialog.destroy()

                native.connect("response", on_native_response)
                native.show()

        def _perform_import(self, src_path: Path, new_name: str | None = None) -> None:
            res = import_layout(self.config_manager, src_path, new_name=new_name)
            name = new_name or src_path.stem
            if res.ok:
                msg = format_import_result_message(True, name, warnings=res.warnings)
                self.set_status_message(msg, is_error=False)
                self.refresh_layouts_list()
                active_key = get_active_layout_key(self.config_manager)
                if name == active_key and self.on_layout_changed:
                    self.on_layout_changed(name)
            else:
                if "already exists" in res.message.lower() or "collision" in res.message.lower():
                    self._prompt_import_name_collision(src_path)
                else:
                    self.set_status_message(res.message, is_error=True)

        def _prompt_import_name_collision(self, src_path: Path) -> None:
            parent = self.get_root() if hasattr(self, "get_root") else None
            win = parent if isinstance(parent, Gtk.Window) else None
            self._show_text_entry_dialog(
                title="Name Collision",
                prompt=f"Layout '{src_path.stem}' already exists. Enter a different name:",
                on_confirm=lambda name: self._perform_import(src_path, new_name=name),
                parent=win,
            )

        def _on_restore_default_clicked(self) -> None:
            parent = self.get_root() if hasattr(self, "get_root") else None
            win = parent if isinstance(parent, Gtk.Window) else None
            body_text = (
                "default.json will be reset to the bundled default layout. "
                "The existing default.json will be saved as default.json.bak."
            )

            if hasattr(Gtk, "AlertDialog"):
                alert = Gtk.AlertDialog(
                    message="Restore Default Layout?",
                    detail=body_text,
                    buttons=["Cancel", "Restore Default"],
                    cancel_button=0,
                    default_button=1,
                )

                def on_alert_finish(dialog: Gtk.AlertDialog, result: Any) -> None:
                    try:
                        if dialog.choose_finish(result) == 1:
                            self._perform_restore_default()
                    except Exception:
                        pass

                alert.choose(win, None, on_alert_finish)
            else:
                self._perform_restore_default()

        def _perform_restore_default(self) -> None:
            res = restore_default_layout(self.config_manager)
            if res.ok:
                self.set_status_message(res.message, is_error=False)
                self.refresh_layouts_list()
                active_key = get_active_layout_key(self.config_manager)
                if active_key == "default" and self.on_layout_changed:
                    self.on_layout_changed("default")
            else:
                self.set_status_message(res.message, is_error=True)

        def _show_text_entry_dialog(
            self,
            title: str,
            prompt: str,
            on_confirm: Callable[[str], None],
            parent: Gtk.Window | None = None,
        ) -> None:
            dialog = Gtk.Window(title=title, modal=True, transient_for=parent)
            dialog.set_default_size(360, 160)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_margin_top(16)
            box.set_margin_bottom(16)
            box.set_margin_start(16)
            box.set_margin_end(16)

            label = Gtk.Label(label=prompt, halign=Gtk.Align.START)
            box.append(label)

            entry = Gtk.Entry()
            box.append(entry)

            btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            btn_box.set_halign(Gtk.Align.END)

            cancel_btn = Gtk.Button(label="Cancel")
            cancel_btn.connect("clicked", lambda _: dialog.close())
            btn_box.append(cancel_btn)

            ok_btn = Gtk.Button(label="OK")

            def on_ok(_: Any) -> None:
                val = entry.get_text()
                dialog.close()
                on_confirm(val)

            ok_btn.connect("clicked", on_ok)
            btn_box.append(ok_btn)

            box.append(btn_box)
            dialog.set_child(box)
            dialog.present()
