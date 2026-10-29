"""Home page view and read-only status widgets for GeezKey."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
try:
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    HAS_ADW = True
except (ValueError, ImportError):
    HAS_ADW = False

from gi.repository import Gtk

from geezkey.core.config_manager import ConfigManager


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


def check_ibus_component_installed(component_path: Path | None = None) -> bool:
    """Check whether the user IBus component XML file exists."""
    if component_path is None:
        component_path = (
            Path.home() / ".local" / "share" / "ibus" / "component" / "geezkey.xml"
        )
    return component_path.is_file()


def get_active_layout_key(config_manager: ConfigManager) -> str:
    """Read the active layout key from config.json, defaulting to 'default'."""
    if config_manager.config_file.is_file():
        try:
            with open(config_manager.config_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict) and "current_layout" in data:
                    return str(data["current_layout"])
        except Exception:
            pass
    return "default"


def get_home_page_data(
    config_manager: ConfigManager,
    component_path: Path | None = None,
    ibus_output: str | None = None,
) -> dict[str, Any]:
    """Gather read-only status data for the home page.

    Pure data-gathering function testable without GTK display.
    """
    config_manager.ensure_initialized()
    active_key = get_active_layout_key(config_manager)
    layout_data, _ = config_manager.load_layout(active_key)
    active_name = layout_data.get("name", active_key)
    available_layouts = config_manager.list_layouts()
    component_installed = check_ibus_component_installed(component_path)
    engine_registered = check_ibus_engine_registered(ibus_output)

    return {
        "input_mode": "(not yet implemented)",
        "active_layout_key": active_key,
        "active_layout_name": active_name,
        "available_layouts": available_layouts,
        "component_installed": component_installed,
        "engine_registered": engine_registered,
    }


if HAS_ADW:

    class HomePage(Adw.PreferencesPage):
        """Read-only home page view using Libadwaita."""

        def __init__(
            self,
            config_manager: ConfigManager,
            component_path: Path | None = None,
            ibus_output: str | None = None,
            **kwargs: Any,
        ) -> None:
            super().__init__(**kwargs)
            self.set_title("Home")
            self.config_manager = config_manager
            self.component_path = component_path
            self.ibus_output = ibus_output

            self._build_ui()

        def _build_ui(self) -> None:
            data = get_home_page_data(
                self.config_manager,
                component_path=self.component_path,
                ibus_output=self.ibus_output,
            )

            # 1. Status Group
            status_group = Adw.PreferencesGroup(title="Status")

            # Input Mode row
            mode_row = Adw.ActionRow(
                title="Input Mode",
                subtitle=f"Input mode: {data['input_mode']}",
            )
            status_group.add(mode_row)

            # Active Layout row
            active_row = Adw.ActionRow(
                title="Active Layout",
                subtitle=f"{data['active_layout_name']} ({data['active_layout_key']})",
            )
            status_group.add(active_row)
            self.add(status_group)

            # 2. Available Layouts Group
            layouts_group = Adw.PreferencesGroup(
                title="Available Layouts",
                description="Layouts installed in configuration directory",
            )
            layouts = data["available_layouts"]
            if layouts:
                for layout_name in layouts:
                    row = Adw.ActionRow(title=layout_name)
                    if layout_name == data["active_layout_key"]:
                        badge = Gtk.Label(label="Active")
                        badge.add_css_class("accent")
                        badge.add_css_class("dim-label")
                        row.add_suffix(badge)
                    layouts_group.add(row)
            else:
                empty_row = Adw.ActionRow(title="No layouts found")
                layouts_group.add(empty_row)
            self.add(layouts_group)

            # 3. IBus Integration Group
            ibus_group = Adw.PreferencesGroup(
                title="IBus Configuration Status",
                description="System integration and component registration",
            )

            comp_status = (
                "Installed (~/.local/share/ibus/component/geezkey.xml)"
                if data["component_installed"]
                else "Not installed (~/.local/share/ibus/component/geezkey.xml missing)"
            )
            comp_row = Adw.ActionRow(
                title="Component XML",
                subtitle=comp_status,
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

else:

    class HomePage(Gtk.Box):
        """Read-only home page view using plain GTK 4."""

        def __init__(
            self,
            config_manager: ConfigManager,
            component_path: Path | None = None,
            ibus_output: str | None = None,
            **kwargs: Any,
        ) -> None:
            super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=16, **kwargs)
            self.set_margin_top(24)
            self.set_margin_bottom(24)
            self.set_margin_start(24)
            self.set_margin_end(24)

            self.config_manager = config_manager
            self.component_path = component_path
            self.ibus_output = ibus_output

            self._build_ui()

        def _build_ui(self) -> None:
            data = get_home_page_data(
                self.config_manager,
                component_path=self.component_path,
                ibus_output=self.ibus_output,
            )

            title_label = Gtk.Label(label="GeezKey Overview")
            title_label.add_css_class("title-1")
            title_label.set_halign(Gtk.Align.START)
            self.append(title_label)

            # Status section
            mode_label = Gtk.Label(
                label=f"Input Mode: {data['input_mode']}",
                halign=Gtk.Align.START,
            )
            self.append(mode_label)

            active_label = Gtk.Label(
                label=f"Active Layout: {data['active_layout_name']} ({data['active_layout_key']})",
                halign=Gtk.Align.START,
            )
            self.append(active_label)

            # Available layouts
            layouts_str = ", ".join(data["available_layouts"]) or "None"
            layouts_label = Gtk.Label(
                label=f"Available Layouts: {layouts_str}",
                halign=Gtk.Align.START,
            )
            self.append(layouts_label)

            # IBus Status
            comp_str = "Installed" if data["component_installed"] else "Not installed"
            comp_label = Gtk.Label(
                label=f"IBus Component XML: {comp_str}",
                halign=Gtk.Align.START,
            )
            self.append(comp_label)

            eng_str = "Registered" if data["engine_registered"] else "Not registered"
            eng_label = Gtk.Label(
                label=f"IBus Engine: {eng_str}",
                halign=Gtk.Align.START,
            )
            self.append(eng_label)
