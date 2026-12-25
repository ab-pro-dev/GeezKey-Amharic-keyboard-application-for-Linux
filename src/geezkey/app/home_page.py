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

from gi.repository import Gio, Gtk, Pango

from geezkey.core.compose_settings import read_timeout_ms
from geezkey.core.config_manager import ConfigManager
from geezkey.core.vowels import get_vowel_sequences, key_to_typing_char
from geezkey.core.layout_manager import (
    create_layout,
    delete_layout,
    export_layout,
    get_active_layout,
    import_layout,
    install_bundled_v2_layout,
    is_builtin_layout,
    restore_default_layout,
    set_active_layout,
)
from geezkey.services.input_source_service import (
    find_component_xml,
    format_component_status,
    get_current_mode_label_cross_desktop,
    get_input_sources_settings,
    lists_geezkey,
    watch_ibus_mode,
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
    return lists_geezkey(ibus_list_engine_output)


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
    layout_infos = get_layout_infos(config_manager)
    available_layouts = [
        info["name"] for info in layout_infos if info.get("schema_version") == 2
    ]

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

    # Read wait time preference (default 1500 ms)
    wait_time_ms = read_timeout_ms(config_manager.config_file)

    active_layout_data, _ = config_manager.load_layout(active_key)
    quick_guide_items = get_quick_guide_data(active_layout_data)

    return {
        "input_mode": input_mode,
        "active_layout_key": active_key,
        "active_layout_name": active_name,
        "available_layouts": available_layouts,
        "component_installed": component_installed,
        "component_path": found_comp,
        "component_status_text": comp_status_text,
        "engine_registered": engine_registered,
        "wait_time_ms": wait_time_ms,
        "quick_guide_items": quick_guide_items,
    }


def get_quick_guide_data(layout_data: dict[str, Any] | None) -> list[tuple[str, str]] | None:
    """Extract (combination_key_string, ethiopic_char) pairs for KEY_H from layout.

    Pure function: reads KEY_H forms 1 to 7 from layers.base and combinations from
    vowels and double_press tables. Returns None if KEY_H has no family.
    """
    if not isinstance(layout_data, dict):
        return None

    layers = layout_data.get("layers", {})
    if not isinstance(layers, dict):
        return None

    base_layer = layers.get("base", {})
    if not isinstance(base_layer, dict):
        return None

    h_family = base_layer.get("KEY_H")
    if not isinstance(h_family, list) or len(h_family) < 7:
        return None

    seqs = get_vowel_sequences(layout_data)

    c_key = "h"
    items: list[tuple[str, str]] = []
    for form_num in (1, 2, 3, 4, 5, 6, 7):
        char = str(h_family[form_num - 1])
        if form_num == 6:
            items.append((c_key, char))
        elif form_num in seqs:
            parts = [c_key] + [key_to_typing_char(k) for k in seqs[form_num]]
            items.append(("+".join(parts), char))

    return items


def get_try_it_hint(layout_data: dict[str, Any] | None) -> str:
    """Return the Try it hint text derived from the layout's vowel table."""
    items = get_quick_guide_data(layout_data)
    if items:
        combo, char = items[0]
        combo_fmt = combo.replace("+", " + ")
        return f"Switch to GeezKey input and type here (e.g. {combo_fmt} = {char})."
    return "Switch to GeezKey input and type here."


def format_quick_guide_text(items: list[tuple[str, str]] | None) -> str:
    """Format quick guide pairs as a single string: 'h+a = ሀ, h+u = ሁ, ...'"""
    if not items:
        return ""
    return ", ".join(f"{combo} = {char}" for combo, char in items)


def is_ethiopic_text(text: str) -> bool:
    """Check if string contains any Ethiopic characters (U+1200..U+137F)."""
    return any(0x1200 <= ord(c) <= 0x137F for c in text)


def _create_status_card(title: str, value: str, desc: str) -> tuple[Gtk.Box, Gtk.Label, Gtk.Label]:
    """Create a styled status card widget with title, large value, and description."""
    card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    card.add_css_class("status-card")
    card.set_hexpand(True)

    t_lbl = Gtk.Label(label=title, halign=Gtk.Align.START)
    t_lbl.add_css_class("status-card-title")
    t_lbl.set_wrap(True)
    card.append(t_lbl)

    v_lbl = Gtk.Label(label=value, halign=Gtk.Align.START)
    v_lbl.add_css_class("status-card-value")
    v_lbl.set_wrap(True)
    v_lbl.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    if is_ethiopic_text(value):
        v_lbl.add_css_class("ethiopic")
    card.append(v_lbl)

    d_lbl = Gtk.Label(label=desc, halign=Gtk.Align.START)
    d_lbl.add_css_class("status-card-desc")
    d_lbl.set_wrap(True)
    d_lbl.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    if is_ethiopic_text(desc):
        d_lbl.add_css_class("ethiopic")
    card.append(d_lbl)

    return card, v_lbl, d_lbl



def _track_ibus_mode(page: Gtk.Widget) -> Callable[[], None]:
    disconnect = None

    def update(name: str | None = None) -> None:
        label = get_current_mode_label_cross_desktop(ibus_engine_output=name)
        page.card_mode_val.set_text(label)
        if hasattr(page, "mode_row"):
            page.mode_row.set_subtitle(label)
        else:
            page.mode_label.set_text(f"Input Mode: {label}")

    def on_map(_page):
        nonlocal disconnect
        disconnect = watch_ibus_mode(update)
        update()

    def on_unmap(_page):
        nonlocal disconnect
        if disconnect:
            disconnect()
            disconnect = None

    mapped = page.connect("map", on_map)
    unmapped = page.connect("unmap", on_unmap)

    def cleanup():
        on_unmap(page)
        page.disconnect(mapped)
        page.disconnect(unmapped)

    return cleanup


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
            self._stop_ibus = None
            if self._settings is None:
                self._stop_ibus = _track_ibus_mode(self)
                return
            if self._settings is not None:
                self._settings_handler_id = self._settings.connect(
                    "changed::mru-sources",
                    self._on_mru_sources_changed,
                )

        def _on_mru_sources_changed(self, settings: Any, key: str) -> None:
            mode_text = get_current_mode_label_cross_desktop(self._settings)
            if hasattr(self, "card_mode_val"):
                self.card_mode_val.set_text(mode_text)
            if hasattr(self, "mode_row"):
                self.mode_row.set_subtitle(mode_text)

        def cleanup(self) -> None:
            """Disconnect settings signal listener if connected."""
            if self._stop_ibus:
                self._stop_ibus()
                self._stop_ibus = None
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

            # 1. Status Cards Grid
            status_group = Adw.PreferencesGroup(title="Status Overview")

            mode_text = get_current_mode_label_cross_desktop(self._settings)
            self.mode_row = Adw.ActionRow(title="Input Mode", subtitle=mode_text)
            self.active_row = Adw.ActionRow(
                title="Active Layout", subtitle=data["active_layout_key"]
            )

            self.status_flowbox = Gtk.FlowBox()
            self.status_flowbox.set_selection_mode(Gtk.SelectionMode.NONE)
            self.status_flowbox.set_max_children_per_line(2)
            self.status_flowbox.set_min_children_per_line(1)
            self.status_flowbox.set_column_spacing(12)
            self.status_flowbox.set_row_spacing(12)
            self.status_flowbox.set_homogeneous(True)
            self.status_flowbox.set_hexpand(True)

            # Card 1: Input Mode
            card_mode, self.card_mode_val, _ = _create_status_card(
                "Input Mode",
                mode_text,
                "Current desktop input source",
            )
            self.status_flowbox.append(card_mode)

            # Card 2: Active Layout
            card_layout, self.card_layout_val, _ = _create_status_card(
                "Active Layout",
                data["active_layout_key"],
                data["active_layout_name"],
            )
            self.status_flowbox.append(card_layout)

            # Card 3: Engine Status
            eng_val = (
                "Registered"
                if data["engine_registered"]
                else ("Installed" if data["component_installed"] else "Not Registered")
            )
            eng_desc = (
                "Registered in ibus list-engine"
                if data["engine_registered"]
                else data["component_status_text"]
            )
            card_eng, self.card_eng_val, _ = _create_status_card(
                "Engine Status",
                eng_val,
                eng_desc,
            )
            self.status_flowbox.append(card_eng)

            # Card 4: Wait Time
            card_wait, self.card_wait_val, _ = _create_status_card(
                "Wait Time",
                f"{data.get('wait_time_ms', 1500)} ms",
                "Vowel timeout (in Preferences)",
            )
            self.status_flowbox.append(card_wait)

            status_group.add(self.status_flowbox)
            self.add(status_group)

            # 2. Quick Guide Group
            self.quick_guide_group = Adw.PreferencesGroup(title="Quick guide")
            self.quick_guide_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            self.quick_guide_card.add_css_class("quick-guide-card")

            self.quick_guide_content_box = Gtk.FlowBox()
            self.quick_guide_content_box.set_selection_mode(Gtk.SelectionMode.NONE)
            self.quick_guide_content_box.set_column_spacing(16)
            self.quick_guide_content_box.set_row_spacing(8)
            self.quick_guide_content_box.set_max_children_per_line(7)
            self.quick_guide_content_box.set_min_children_per_line(1)

            self.quick_guide_card.append(self.quick_guide_content_box)
            self.quick_guide_group.add(self.quick_guide_card)
            self.add(self.quick_guide_group)

            # 3. Try It Group
            self.try_it_group = Adw.PreferencesGroup(
                title="Try it",
                description="Switch to GeezKey input and type here.",
            )
            btn_clear = Gtk.Button(label="Clear")
            btn_clear.connect("clicked", self._on_try_it_clear_clicked)
            self.try_it_group.set_header_suffix(btn_clear)

            scrolled_try_it = Gtk.ScrolledWindow()
            scrolled_try_it.set_min_content_height(96)
            scrolled_try_it.set_hexpand(True)
            self.try_it_view = Gtk.TextView()
            self.try_it_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
            self.try_it_view.add_css_class("ethiopic")
            self.try_it_view.add_css_class("try-it-view")
            self.try_it_buffer = self.try_it_view.get_buffer()
            scrolled_try_it.set_child(self.try_it_view)
            self.try_it_group.add(scrolled_try_it)
            self.add(self.try_it_group)

            self._update_quick_guide()

            # 4. Available Layouts Group
            self.layouts_group = Adw.PreferencesGroup(
                title="Available Layouts",
                description="Layouts installed in configuration directory",
            )

            # Group action buttons
            self.header_btn_box = Gtk.FlowBox()
            self.header_btn_box.set_selection_mode(Gtk.SelectionMode.NONE)
            self.header_btn_box.set_column_spacing(6)
            self.header_btn_box.set_row_spacing(6)
            self.header_btn_box.set_max_children_per_line(3)
            self.header_btn_box.set_min_children_per_line(1)

            btn_new = Gtk.Button(label="New...")
            btn_new.connect("clicked", lambda _: self._on_new_layout_clicked())
            btn_import = Gtk.Button(label="Import...")
            btn_import.connect("clicked", lambda _: self._on_import_clicked())
            btn_restore = Gtk.Button(label="Restore Default")
            btn_restore.connect("clicked", lambda _: self._on_restore_default_clicked())

            self.header_btn_box.append(btn_new)
            self.header_btn_box.append(btn_import)
            self.header_btn_box.append(btn_restore)

            self.narrow_btn_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
            self.narrow_btn_row.set_margin_bottom(8)
            self.narrow_btn_row.set_visible(False)
            self.layouts_group.add(self.narrow_btn_row)

            self.layouts_group.set_header_suffix(self.header_btn_box)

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

        def set_narrow_mode(self, is_narrow: bool) -> None:
            """Adjust layout elements for narrow (< 640px) vs wide display."""
            if hasattr(self, "status_flowbox"):
                self.status_flowbox.set_max_children_per_line(1 if is_narrow else 2)

            if hasattr(self, "layouts_group") and hasattr(self, "header_btn_box") and hasattr(self, "narrow_btn_row"):
                if is_narrow:
                    if self.layouts_group.get_header_suffix() == self.header_btn_box:
                        self.layouts_group.set_header_suffix(None)
                    if self.header_btn_box.get_parent() != self.narrow_btn_row:
                        self.narrow_btn_row.append(self.header_btn_box)
                    self.narrow_btn_row.set_visible(True)
                else:
                    if self.header_btn_box.get_parent() == self.narrow_btn_row:
                        self.narrow_btn_row.remove(self.header_btn_box)
                    self.layouts_group.set_header_suffix(self.header_btn_box)
                    self.narrow_btn_row.set_visible(False)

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
                    if is_ethiopic_text(layout_name):
                        row.add_css_class("ethiopic")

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

                    btn_delete = Gtk.Button.new_from_icon_name("user-trash-symbolic")
                    btn_delete.add_css_class("flat")
                    if is_active:
                        btn_delete.set_sensitive(False)
                        btn_delete.set_tooltip_text(
                            "The active layout cannot be deleted. Switch to another layout first."
                        )
                    elif is_builtin_layout(layout_name):
                        btn_delete.set_sensitive(False)
                        btn_delete.set_tooltip_text(
                            "Built-in layouts cannot be deleted. Use Restore Default instead."
                        )
                    else:
                        btn_delete.set_sensitive(True)
                        btn_delete.set_tooltip_text("Delete layout")
                        btn_delete.connect(
                            "clicked",
                            lambda _, name=layout_name: self._on_delete_layout_clicked(name),
                        )
                    row.add_suffix(btn_delete)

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

        def _update_quick_guide(self) -> None:
            """Update quick guide card content or hide if KEY_H has no family."""
            active_key = get_active_layout_key(self.config_manager)
            layout_data, _ = self.config_manager.load_layout(active_key)
            if hasattr(self, "try_it_group"):
                self.try_it_group.set_description(get_try_it_hint(layout_data))
            if hasattr(self, "try_it_hint_label"):
                self.try_it_hint_label.set_text(get_try_it_hint(layout_data))
            items = get_quick_guide_data(layout_data)
            if items is None:
                if hasattr(self, "quick_guide_group"):
                    self.quick_guide_group.set_visible(False)
                if hasattr(self, "quick_guide_card"):
                    self.quick_guide_card.set_visible(False)
                return

            if hasattr(self, "quick_guide_group"):
                self.quick_guide_group.set_visible(True)
            if hasattr(self, "quick_guide_card"):
                self.quick_guide_card.set_visible(True)

            if hasattr(self, "quick_guide_content_box"):
                child = self.quick_guide_content_box.get_first_child()
                while child is not None:
                    next_child = child.get_next_sibling()
                    self.quick_guide_content_box.remove(child)
                    child = next_child

                for combo, char in items:
                    item_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
                    lbl_latin = Gtk.Label(label=f"{combo} = ")
                    lbl_latin.add_css_class("quick-guide-item")
                    lbl_ethiopic = Gtk.Label(label=char)
                    lbl_ethiopic.add_css_class("quick-guide-item")
                    lbl_ethiopic.add_css_class("ethiopic")
                    item_box.append(lbl_latin)
                    item_box.append(lbl_ethiopic)
                    self.quick_guide_content_box.append(item_box)

        def _on_try_it_clear_clicked(self, _btn: Gtk.Button) -> None:
            """Clear the Try It scratchpad buffer."""
            if hasattr(self, "try_it_buffer") and self.try_it_buffer is not None:
                self.try_it_buffer.set_text("")

        def refresh_layouts_list(self) -> None:
            """Refresh the available layouts list and active layout display."""
            active_key = get_active_layout_key(self.config_manager)

            if hasattr(self, "card_layout_val"):
                self.card_layout_val.set_text(active_key)
            if hasattr(self, "active_row"):
                self.active_row.set_subtitle(active_key)

            self._update_quick_guide()

            available = [
                info["name"]
                for info in get_layout_infos(self.config_manager)
                if info.get("schema_version") == 2
            ]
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

            if HAS_ADW and hasattr(Adw, "AlertDialog"):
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

            if HAS_ADW and hasattr(Adw, "AlertDialog"):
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

            if HAS_ADW and hasattr(Adw, "AlertDialog"):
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

        def _on_delete_layout_clicked(self, name: str) -> None:
            parent = self.get_root() if hasattr(self, "get_root") else None
            win = parent if isinstance(parent, Gtk.Window) else None

            heading = f"Delete layout '{name}'?"
            body = "It will be moved to the Trash."

            if HAS_ADW and hasattr(Adw, "AlertDialog"):
                dialog = Adw.AlertDialog(
                    heading=heading,
                    body=body,
                )
                dialog.add_response("cancel", "Cancel")
                dialog.add_response("delete", "Delete")
                dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
                dialog.set_default_response("cancel")
                dialog.set_close_response("cancel")

                def on_response(_d: Any, response: str) -> None:
                    if response == "delete":
                        self._perform_delete_layout(name)

                dialog.connect("response", on_response)
                dialog.present(win)
            elif hasattr(Gtk, "AlertDialog"):
                alert = Gtk.AlertDialog(
                    message=heading,
                    detail=body,
                    buttons=["Cancel", "Delete"],
                    cancel_button=0,
                    default_button=0,
                )

                def on_alert_finish(dialog: Gtk.AlertDialog, result: Any) -> None:
                    try:
                        if dialog.choose_finish(result) == 1:
                            self._perform_delete_layout(name)
                    except Exception:
                        pass

                alert.choose(win, None, on_alert_finish)
            else:
                self._show_delete_confirmation_dialog(name, parent=win)

        def _perform_delete_layout(self, name: str) -> None:
            res = delete_layout(self.config_manager, name)
            if res.ok:
                msg = f"Layout '{name}' deleted"
                self.set_status_message(msg, is_error=False)
                self.refresh_layouts_list()
                parent = self.get_root() if hasattr(self, "get_root") else None
                win = parent if isinstance(parent, Gtk.Window) else None
                if win and hasattr(win, "add_toast") and HAS_ADW and hasattr(Adw, "Toast"):
                    win.add_toast(Adw.Toast.new(msg))
            else:
                self.set_status_message(res.message, is_error=True)

        def _show_delete_confirmation_dialog(
            self, name: str, parent: Gtk.Window | None = None
        ) -> None:
            dialog = Gtk.Window(title="Delete Layout", modal=True, transient_for=parent)
            dialog.set_default_size(360, 150)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_margin_top(16)
            box.set_margin_bottom(16)
            box.set_margin_start(16)
            box.set_margin_end(16)

            lbl_head = Gtk.Label(label=f"Delete layout '{name}'?", halign=Gtk.Align.START)
            lbl_head.add_css_class("heading")
            box.append(lbl_head)

            lbl_body = Gtk.Label(label="It will be moved to the Trash.", halign=Gtk.Align.START)
            box.append(lbl_body)

            btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            btn_box.set_halign(Gtk.Align.END)

            cancel_btn = Gtk.Button(label="Cancel")
            cancel_btn.connect("clicked", lambda _: dialog.close())
            btn_box.append(cancel_btn)

            del_btn = Gtk.Button(label="Delete")
            del_btn.add_css_class("destructive-action")

            def on_del(_: Any) -> None:
                dialog.close()
                self._perform_delete_layout(name)

            del_btn.connect("clicked", on_del)
            btn_box.append(del_btn)

            box.append(btn_box)
            dialog.set_child(box)
            dialog.present()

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
            self._stop_ibus = None
            if self._settings is None:
                self._stop_ibus = _track_ibus_mode(self)
                return
            if self._settings is not None:
                self._settings_handler_id = self._settings.connect(
                    "changed::mru-sources",
                    self._on_mru_sources_changed,
                )

        def _on_mru_sources_changed(self, settings: Any, key: str) -> None:
            mode_text = get_current_mode_label_cross_desktop(self._settings)
            if hasattr(self, "card_mode_val"):
                self.card_mode_val.set_text(mode_text)
            if hasattr(self, "mode_label"):
                self.mode_label.set_text(f"Input Mode: {mode_text}")

        def cleanup(self) -> None:
            """Disconnect settings signal listener if connected."""
            if self._stop_ibus:
                self._stop_ibus()
                self._stop_ibus = None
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

            # Status section: cards grid
            mode_text = get_current_mode_label_cross_desktop(self._settings)
            self.mode_label = Gtk.Label(
                label=f"Input Mode: {mode_text}",
                halign=Gtk.Align.START,
                visible=False,
            )
            self.append(self.mode_label)

            self.active_label = Gtk.Label(
                label=f"Active Layout: {data['active_layout_key']}",
                halign=Gtk.Align.START,
                visible=False,
            )
            self.append(self.active_label)

            self.status_flowbox = Gtk.FlowBox()
            self.status_flowbox.set_selection_mode(Gtk.SelectionMode.NONE)
            self.status_flowbox.set_max_children_per_line(2)
            self.status_flowbox.set_min_children_per_line(1)
            self.status_flowbox.set_column_spacing(12)
            self.status_flowbox.set_row_spacing(12)
            self.status_flowbox.set_homogeneous(True)
            self.status_flowbox.set_hexpand(True)

            card_mode, self.card_mode_val, _ = _create_status_card(
                "Input Mode",
                mode_text,
                "Current desktop input source",
            )
            self.status_flowbox.append(card_mode)

            card_layout, self.card_layout_val, _ = _create_status_card(
                "Active Layout",
                data["active_layout_key"],
                data["active_layout_name"],
            )
            self.status_flowbox.append(card_layout)

            eng_val = (
                "Registered"
                if data["engine_registered"]
                else ("Installed" if data["component_installed"] else "Not Registered")
            )
            eng_desc = (
                "Registered in ibus list-engine"
                if data["engine_registered"]
                else data["component_status_text"]
            )
            card_eng, self.card_eng_val, _ = _create_status_card(
                "Engine Status",
                eng_val,
                eng_desc,
            )
            self.status_flowbox.append(card_eng)

            card_wait, self.card_wait_val, _ = _create_status_card(
                "Wait Time",
                f"{data.get('wait_time_ms', 1500)} ms",
                "Vowel timeout (in Preferences)",
            )
            self.status_flowbox.append(card_wait)

            self.append(self.status_flowbox)

            # 2. Quick Guide Section
            self.quick_guide_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            self.quick_guide_card.add_css_class("quick-guide-card")

            lbl_qg_title = Gtk.Label(label="Quick guide", halign=Gtk.Align.START)
            lbl_qg_title.add_css_class("quick-guide-title")
            self.quick_guide_card.append(lbl_qg_title)

            self.quick_guide_content_box = Gtk.FlowBox()
            self.quick_guide_content_box.set_selection_mode(Gtk.SelectionMode.NONE)
            self.quick_guide_content_box.set_column_spacing(16)
            self.quick_guide_content_box.set_row_spacing(8)
            self.quick_guide_content_box.set_max_children_per_line(7)
            self.quick_guide_content_box.set_min_children_per_line(1)
            self.quick_guide_card.append(self.quick_guide_content_box)
            self.append(self.quick_guide_card)

            # 3. Try It Section
            self.try_it_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            self.try_it_card.add_css_class("try-it-card")

            header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            lbl_try_title = Gtk.Label(label="Try it", halign=Gtk.Align.START)
            lbl_try_title.add_css_class("try-it-title")
            lbl_try_title.set_hexpand(True)
            btn_clear = Gtk.Button(label="Clear", halign=Gtk.Align.END)
            btn_clear.connect("clicked", self._on_try_it_clear_clicked)
            header_box.append(lbl_try_title)
            header_box.append(btn_clear)
            self.try_it_card.append(header_box)

            self.try_it_hint_label = Gtk.Label(
                label="Switch to GeezKey input and type here.", halign=Gtk.Align.START
            )
            self.try_it_hint_label.add_css_class("try-it-hint")
            self.try_it_hint_label.set_wrap(True)
            self.try_it_card.append(self.try_it_hint_label)

            scrolled_try_it = Gtk.ScrolledWindow()
            scrolled_try_it.set_min_content_height(96)
            scrolled_try_it.set_hexpand(True)
            self.try_it_view = Gtk.TextView()
            self.try_it_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
            self.try_it_view.add_css_class("ethiopic")
            self.try_it_view.add_css_class("try-it-view")
            self.try_it_buffer = self.try_it_view.get_buffer()
            scrolled_try_it.set_child(self.try_it_view)
            self.try_it_card.append(scrolled_try_it)
            self.append(self.try_it_card)

            self._update_quick_guide()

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

                    btn_delete = Gtk.Button.new_from_icon_name("user-trash-symbolic")
                    btn_delete.add_css_class("flat")
                    if is_active:
                        btn_delete.set_sensitive(False)
                        btn_delete.set_tooltip_text(
                            "The active layout cannot be deleted. Switch to another layout first."
                        )
                    elif is_builtin_layout(layout_name):
                        btn_delete.set_sensitive(False)
                        btn_delete.set_tooltip_text(
                            "Built-in layouts cannot be deleted. Use Restore Default instead."
                        )
                    else:
                        btn_delete.set_sensitive(True)
                        btn_delete.set_tooltip_text("Delete layout")
                        btn_delete.connect(
                            "clicked",
                            lambda _, name=layout_name: self._on_delete_layout_clicked(name),
                        )
                    row_box.append(btn_delete)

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

        def _update_quick_guide(self) -> None:
            """Update quick guide card content or hide if KEY_H has no family."""
            active_key = get_active_layout_key(self.config_manager)
            layout_data, _ = self.config_manager.load_layout(active_key)
            if hasattr(self, "try_it_group"):
                self.try_it_group.set_description(get_try_it_hint(layout_data))
            if hasattr(self, "try_it_hint_label"):
                self.try_it_hint_label.set_text(get_try_it_hint(layout_data))
            items = get_quick_guide_data(layout_data)
            if items is None:
                if hasattr(self, "quick_guide_card"):
                    self.quick_guide_card.set_visible(False)
                return

            if hasattr(self, "quick_guide_card"):
                self.quick_guide_card.set_visible(True)

            if hasattr(self, "quick_guide_content_box"):
                child = self.quick_guide_content_box.get_first_child()
                while child is not None:
                    next_child = child.get_next_sibling()
                    self.quick_guide_content_box.remove(child)
                    child = next_child

                for combo, char in items:
                    item_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
                    lbl_latin = Gtk.Label(label=f"{combo} = ")
                    lbl_latin.add_css_class("quick-guide-item")
                    lbl_ethiopic = Gtk.Label(label=char)
                    lbl_ethiopic.add_css_class("quick-guide-item")
                    lbl_ethiopic.add_css_class("ethiopic")
                    item_box.append(lbl_latin)
                    item_box.append(lbl_ethiopic)
                    self.quick_guide_content_box.append(item_box)

        def _on_try_it_clear_clicked(self, _btn: Gtk.Button) -> None:
            """Clear the Try It scratchpad buffer."""
            if hasattr(self, "try_it_buffer") and self.try_it_buffer is not None:
                self.try_it_buffer.set_text("")

        def set_narrow_mode(self, is_narrow: bool) -> None:
            """Adjust status cards for narrow (< 640px) vs wide display."""
            if hasattr(self, "status_flowbox"):
                self.status_flowbox.set_max_children_per_line(1 if is_narrow else 2)

        def refresh_layouts_list(self) -> None:
            active_key = get_active_layout_key(self.config_manager)

            if hasattr(self, "card_layout_val"):
                self.card_layout_val.set_text(active_key)
            if hasattr(self, "active_label"):
                self.active_label.set_text(f"Active Layout: {active_key}")

            self._update_quick_guide()

            available = [
                info["name"]
                for info in get_layout_infos(self.config_manager)
                if info.get("schema_version") == 2
            ]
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

        def _on_delete_layout_clicked(self, name: str) -> None:
            parent = self.get_root() if hasattr(self, "get_root") else None
            win = parent if isinstance(parent, Gtk.Window) else None

            heading = f"Delete layout '{name}'?"
            body = "It will be moved to the Trash."

            if HAS_ADW and hasattr(Adw, "AlertDialog"):
                dialog = Adw.AlertDialog(
                    heading=heading,
                    body=body,
                )
                dialog.add_response("cancel", "Cancel")
                dialog.add_response("delete", "Delete")
                dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
                dialog.set_default_response("cancel")
                dialog.set_close_response("cancel")

                def on_response(_d: Any, response: str) -> None:
                    if response == "delete":
                        self._perform_delete_layout(name)

                dialog.connect("response", on_response)
                dialog.present(win)
            elif hasattr(Gtk, "AlertDialog"):
                alert = Gtk.AlertDialog(
                    message=heading,
                    detail=body,
                    buttons=["Cancel", "Delete"],
                    cancel_button=0,
                    default_button=0,
                )

                def on_alert_finish(dialog: Gtk.AlertDialog, result: Any) -> None:
                    try:
                        if dialog.choose_finish(result) == 1:
                            self._perform_delete_layout(name)
                    except Exception:
                        pass

                alert.choose(win, None, on_alert_finish)
            else:
                self._show_delete_confirmation_dialog(name, parent=win)

        def _perform_delete_layout(self, name: str) -> None:
            res = delete_layout(self.config_manager, name)
            if res.ok:
                msg = f"Layout '{name}' deleted"
                self.set_status_message(msg, is_error=False)
                self.refresh_layouts_list()
                parent = self.get_root() if hasattr(self, "get_root") else None
                win = parent if isinstance(parent, Gtk.Window) else None
                if win and hasattr(win, "add_toast") and HAS_ADW and hasattr(Adw, "Toast"):
                    win.add_toast(Adw.Toast.new(msg))
            else:
                self.set_status_message(res.message, is_error=True)

        def _show_delete_confirmation_dialog(
            self, name: str, parent: Gtk.Window | None = None
        ) -> None:
            dialog = Gtk.Window(title="Delete Layout", modal=True, transient_for=parent)
            dialog.set_default_size(360, 150)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_margin_top(16)
            box.set_margin_bottom(16)
            box.set_margin_start(16)
            box.set_margin_end(16)

            lbl_head = Gtk.Label(label=f"Delete layout '{name}'?", halign=Gtk.Align.START)
            lbl_head.add_css_class("heading")
            box.append(lbl_head)

            lbl_body = Gtk.Label(label="It will be moved to the Trash.", halign=Gtk.Align.START)
            box.append(lbl_body)

            btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            btn_box.set_halign(Gtk.Align.END)

            cancel_btn = Gtk.Button(label="Cancel")
            cancel_btn.connect("clicked", lambda _: dialog.close())
            btn_box.append(cancel_btn)

            del_btn = Gtk.Button(label="Delete")
            del_btn.add_css_class("destructive-action")

            def on_del(_: Any) -> None:
                dialog.close()
                self._perform_delete_layout(name)

            del_btn.connect("clicked", on_del)
            btn_box.append(del_btn)

            box.append(btn_box)
            dialog.set_child(box)
            dialog.present()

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
