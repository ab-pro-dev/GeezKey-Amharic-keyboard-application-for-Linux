"""Preferences page for general application settings."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
try:
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    HAS_ADW = True
except (ValueError, ImportError):
    HAS_ADW = False

from gi.repository import Gio, Gtk

from geezkey.core.compose_settings import (
    DEFAULT_COMPOSE_TIMEOUT_MS,
    clamp_timeout,
)
from geezkey.core.config_manager import ConfigManager
from geezkey.services.autostart_service import (
    disable_autostart,
    enable_autostart,
    is_autostart_enabled,
)

DEFAULT_PREFERENCES: dict[str, Any] = {
    "theme": "system",
    "enable_osk": False,
    "launch_on_login": False,
    "compose_timeout_ms": DEFAULT_COMPOSE_TIMEOUT_MS,
    "labialized_shortcuts": True,
}

VALID_THEMES = ("system", "light", "dark")
THEME_INDEX_MAP = {"system": 0, "light": 1, "dark": 2}
INDEX_THEME_MAP = {0: "system", 1: "light", 2: "dark"}


def validate_theme_choice(theme: Any) -> str:
    """Validate theme choice, returning valid theme or 'system' fallback."""
    if isinstance(theme, str) and theme.lower() in VALID_THEMES:
        return theme.lower()
    return "system"


def load_preferences(config_manager: ConfigManager) -> dict[str, Any]:
    """Load general application preferences from config.json."""
    if not config_manager.config_file.is_file():
        return dict(DEFAULT_PREFERENCES)

    try:
        with open(config_manager.config_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                prefs = data.get("preferences", {})
                if isinstance(prefs, dict):
                    return {
                        "theme": validate_theme_choice(
                            prefs.get("theme", DEFAULT_PREFERENCES["theme"])
                        ),
                        "enable_osk": bool(
                            prefs.get("enable_osk", DEFAULT_PREFERENCES["enable_osk"])
                        ),
                        "launch_on_login": bool(
                            prefs.get(
                                "launch_on_login",
                                DEFAULT_PREFERENCES["launch_on_login"],
                            )
                        ),
                        "compose_timeout_ms": clamp_timeout(
                            prefs.get(
                                "compose_timeout_ms",
                                DEFAULT_PREFERENCES["compose_timeout_ms"],
                            )
                        ),
                        "labialized_shortcuts": bool(
                            prefs.get(
                                "labialized_shortcuts",
                                DEFAULT_PREFERENCES["labialized_shortcuts"],
                            )
                        ),
                    }
    except Exception:
        pass

    return dict(DEFAULT_PREFERENCES)


def save_preference(config_manager: ConfigManager, key: str, value: Any) -> None:
    """Save an individual preference immediately to config.json."""
    if key not in DEFAULT_PREFERENCES:
        return

    if key == "theme":
        value = validate_theme_choice(value)
    elif key in ("enable_osk", "launch_on_login", "labialized_shortcuts"):
        value = bool(value)
    elif key == "compose_timeout_ms":
        value = clamp_timeout(value)

    config_manager.ensure_initialized()
    data: dict[str, Any] = {}
    if config_manager.config_file.is_file():
        try:
            with open(config_manager.config_file, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    data = loaded
        except Exception:
            data = {}

    prefs = data.setdefault("preferences", {})
    if not isinstance(prefs, dict):
        data["preferences"] = {}
        prefs = data["preferences"]

    prefs[key] = value

    try:
        from geezkey.core.config_manager import write_private_json
        write_private_json(config_manager.config_file, data, dir=config_manager.config_dir)
    except Exception:
        pass


def is_system_dark() -> bool:
    """Detect whether system theme / GNOME preference is dark mode."""
    try:
        source = Gio.SettingsSchemaSource.get_default()
        if source and source.lookup("org.gnome.desktop.interface", True):
            settings = Gio.Settings(schema_id="org.gnome.desktop.interface")
            scheme = settings.get_string("color-scheme")
            if scheme == "prefer-dark":
                return True
            if scheme == "prefer-light":
                return False
            gtk_theme = settings.get_string("gtk-theme") or ""
            return "dark" in gtk_theme.lower()
    except Exception:
        pass
    try:
        settings = Gtk.Settings.get_default()
        if settings is not None:
            theme_name = settings.get_property("gtk-theme-name") or ""
            return "dark" in theme_name.lower()
    except Exception:
        pass
    return False


def is_dark_mode_active() -> bool:
    """Check if the current active color scheme is dark (supports Adw and GTK)."""
    if HAS_ADW:
        try:
            return Adw.StyleManager.get_default().get_dark()
        except Exception:
            return False
    try:
        settings = Gtk.Settings.get_default()
        if settings is not None:
            return bool(settings.get_property("gtk-application-prefer-dark-theme"))
    except Exception:
        pass
    return is_system_dark()


def apply_theme(theme: str) -> None:
    """Apply the specified color scheme to the application."""
    norm_theme = validate_theme_choice(theme)
    if HAS_ADW:
        try:
            style_manager = Adw.StyleManager.get_default()
            if norm_theme == "light":
                style_manager.set_color_scheme(Adw.ColorScheme.FORCE_LIGHT)
            elif norm_theme == "dark":
                style_manager.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
            else:
                style_manager.set_color_scheme(Adw.ColorScheme.DEFAULT)
        except Exception:
            pass
    else:
        try:
            settings = Gtk.Settings.get_default()
            if settings:
                if norm_theme == "dark":
                    settings.set_property("gtk-application-prefer-dark-theme", True)
                elif norm_theme == "light":
                    settings.set_property("gtk-application-prefer-dark-theme", False)
                else:
                    settings.set_property(
                        "gtk-application-prefer-dark-theme", is_system_dark()
                    )
        except Exception:
            pass


if HAS_ADW:

    class PreferencesPage(Adw.PreferencesPage):
        """Preferences page using Libadwaita."""

        def __init__(self, config_manager: ConfigManager, **kwargs: Any) -> None:
            super().__init__(**kwargs)
            self.set_title("Preferences")
            self.config_manager = config_manager
            self._loading = True
            self._build_ui()
            self._loading = False

        def _build_ui(self) -> None:
            prefs = load_preferences(self.config_manager)

            # 1. Appearance Group
            appearance_group = Adw.PreferencesGroup(
                title="Appearance",
                description="Visual style and appearance preferences",
            )

            theme_model = Gtk.StringList.new(["System", "Light", "Dark"])
            self.theme_row = Adw.ComboRow(
                title="Theme",
                subtitle="Choose application color theme",
                model=theme_model,
            )
            theme_idx = THEME_INDEX_MAP.get(prefs.get("theme", "system"), 0)
            self.theme_row.set_selected(theme_idx)
            self.theme_row.connect("notify::selected", self._on_theme_changed)
            appearance_group.add(self.theme_row)
            self.add(appearance_group)

            # 2. Behavior Group
            behavior_group = Adw.PreferencesGroup(
                title="Behavior",
                description="Input and display behavior",
            )

            self.osk_row = Adw.SwitchRow(
                title="On-Screen Keyboard",
                subtitle="Show virtual keyboard for text input (preview)",
            )
            self.osk_row.set_active(prefs.get("enable_osk", False))
            self.osk_row.connect("notify::active", self._on_osk_changed)
            self.osk_row.set_visible(False)
            behavior_group.add(self.osk_row)

            self.timeout_row = Adw.SpinRow.new_with_range(200, 5000, 100)
            self.timeout_row.set_title("Vowel typing wait time")
            self.timeout_row.set_subtitle(
                "Wait time for vowel combinations (ms); applies when you click into a text field"
            )
            stored_timeout = prefs.get(
                "compose_timeout_ms", DEFAULT_PREFERENCES["compose_timeout_ms"]
            )
            self.timeout_row.set_value(stored_timeout)
            self.timeout_row.connect("notify::value", self._on_timeout_changed)
            behavior_group.add(self.timeout_row)

            self.labialized_row = Adw.SwitchRow(
                title="Labialized letter shortcuts",
                subtitle="Ctrl+Shift+letter types ኋ ሏ ሟ ... Turn off if you need Ctrl+Shift shortcuts of other apps (for example terminal copy and paste) while typing Amharic. Applies when you click into a text field.",
            )
            self.labialized_row.set_active(prefs.get("labialized_shortcuts", True))
            self.labialized_row.connect("notify::active", self._on_labialized_changed)
            behavior_group.add(self.labialized_row)
            self.add(behavior_group)

            # 3. Startup Group
            startup_group = Adw.PreferencesGroup(
                title="Startup",
                description="Application startup options",
            )

            self.login_row = Adw.SwitchRow(
                title="Launch on Login",
                subtitle="Start GeezKey automatically upon user login",
            )
            initial_autostart = is_autostart_enabled() or prefs.get("launch_on_login", False)
            self.login_row.set_active(initial_autostart)
            self.login_row.connect("notify::active", self._on_login_changed)
            startup_group.add(self.login_row)
            self.add(startup_group)

        def _on_theme_changed(self, row: Adw.ComboRow, _param: Any) -> None:
            if self._loading:
                return
            idx = row.get_selected()
            theme = INDEX_THEME_MAP.get(idx, "system")
            save_preference(self.config_manager, "theme", theme)
            apply_theme(theme)
            root = self.get_root() if hasattr(self, "get_root") else None
            if root is not None and hasattr(root, "_update_theme_class"):
                root._update_theme_class()

        def _on_osk_changed(self, row: Adw.SwitchRow, _param: Any) -> None:
            if self._loading:
                return
            active = row.get_active()
            save_preference(self.config_manager, "enable_osk", active)

        def _on_login_changed(self, row: Adw.SwitchRow, _param: Any) -> None:
            if self._loading:
                return
            active = row.get_active()
            success, msg = enable_autostart() if active else disable_autostart()
            if not success:
                self._loading = True
                row.set_active(not active)
                self._loading = False
                row.set_subtitle(f"Error: {msg}")
                return
            row.set_subtitle("Start GeezKey automatically upon user login")
            save_preference(self.config_manager, "launch_on_login", active)

        def _on_timeout_changed(self, row: Adw.SpinRow, _param: Any) -> None:
            if self._loading:
                return
            val = clamp_timeout(int(row.get_value()))
            save_preference(self.config_manager, "compose_timeout_ms", val)

        def _on_labialized_changed(self, row: Adw.SwitchRow, _param: Any) -> None:
            if self._loading:
                return
            active = row.get_active()
            save_preference(self.config_manager, "labialized_shortcuts", active)

else:

    class PreferencesPage(Gtk.Box):
        """Preferences page fallback for plain GTK 4."""

        def __init__(self, config_manager: ConfigManager, **kwargs: Any) -> None:
            super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=16, **kwargs)
            self.set_margin_top(20)
            self.set_margin_bottom(20)
            self.set_margin_start(20)
            self.set_margin_end(20)

            self.config_manager = config_manager
            self._loading = True
            self._build_ui()
            self._loading = False

        def _build_ui(self) -> None:
            title = Gtk.Label(label="Preferences", halign=Gtk.Align.START)
            title.add_css_class("title-2")
            self.append(title)

            prefs = load_preferences(self.config_manager)

            # Theme
            theme_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            theme_box.append(Gtk.Label(label="Theme:", halign=Gtk.Align.START))
            self.theme_dropdown = Gtk.DropDown.new_from_strings(["System", "Light", "Dark"])
            theme_idx = THEME_INDEX_MAP.get(prefs.get("theme", "system"), 0)
            self.theme_dropdown.set_selected(theme_idx)
            self.theme_dropdown.connect("notify::selected", self._on_theme_changed)
            theme_box.append(self.theme_dropdown)
            self.append(theme_box)

            # OSK
            osk_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            osk_box.append(Gtk.Label(label="On-Screen Keyboard:", halign=Gtk.Align.START))
            self.osk_switch = Gtk.Switch()
            self.osk_switch.set_active(prefs.get("enable_osk", False))
            self.osk_switch.connect("notify::active", self._on_osk_changed)
            osk_box.append(self.osk_switch)
            osk_box.set_visible(False)
            self.append(osk_box)

            # Vowel typing wait time
            timeout_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            timeout_box.append(Gtk.Label(label="Vowel typing wait time:", halign=Gtk.Align.START))
            stored_timeout = prefs.get(
                "compose_timeout_ms", DEFAULT_PREFERENCES["compose_timeout_ms"]
            )
            self.timeout_label = Gtk.Label(label=f"{stored_timeout} ms", halign=Gtk.Align.START)
            timeout_box.append(self.timeout_label)
            self.append(timeout_box)

            # Labialized letter shortcuts
            lab_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            lab_box.append(Gtk.Label(label="Labialized letter shortcuts:", halign=Gtk.Align.START))
            self.labialized_switch = Gtk.Switch()
            self.labialized_switch.set_active(prefs.get("labialized_shortcuts", True))
            self.labialized_switch.connect("notify::active", self._on_labialized_changed)
            lab_box.append(self.labialized_switch)
            self.append(lab_box)

            # Launch on Login
            login_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            login_box.append(Gtk.Label(label="Launch on Login:", halign=Gtk.Align.START))
            self.login_switch = Gtk.Switch()
            initial_autostart = is_autostart_enabled() or prefs.get("launch_on_login", False)
            self.login_switch.set_active(initial_autostart)
            self.login_switch.connect("notify::active", self._on_login_changed)
            login_box.append(self.login_switch)
            self.append(login_box)

            self.login_status = Gtk.Label(label="", halign=Gtk.Align.START)
            self.append(self.login_status)

        def _on_theme_changed(self, dropdown: Gtk.DropDown, _param: Any) -> None:
            if self._loading:
                return
            idx = dropdown.get_selected()
            theme = INDEX_THEME_MAP.get(idx, "system")
            save_preference(self.config_manager, "theme", theme)
            apply_theme(theme)
            root = self.get_root() if hasattr(self, "get_root") else None
            if root is not None and hasattr(root, "_update_theme_class"):
                root._update_theme_class()

        def _on_osk_changed(self, switch: Gtk.Switch, _param: Any) -> None:
            if self._loading:
                return
            save_preference(self.config_manager, "enable_osk", switch.get_active())

        def _on_labialized_changed(self, switch: Gtk.Switch, _param: Any) -> None:
            if self._loading:
                return
            save_preference(self.config_manager, "labialized_shortcuts", switch.get_active())

        def _on_login_changed(self, switch: Gtk.Switch, _param: Any) -> None:
            if self._loading:
                return
            active = switch.get_active()
            success, msg = enable_autostart() if active else disable_autostart()
            if not success:
                self._loading = True
                switch.set_active(not active)
                self._loading = False
                self.login_status.set_text(f"Error: {msg}")
                return
            self.login_status.set_text("")
            save_preference(self.config_manager, "launch_on_login", active)
