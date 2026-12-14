"""Main window and application classes for GeezKey."""

from __future__ import annotations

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

from gi.repository import Gdk, GObject, Gtk

from geezkey.app.about_page import AboutPage, get_app_logo_image, get_app_version
from geezkey.app.assignments_page import AssignmentsPage
from geezkey.app.home_page import HomePage
from geezkey.app.layout_page import LayoutPage
from geezkey.app.preferences_page import (
    PreferencesPage,
    apply_theme,
    is_dark_mode_active,
    load_preferences,
)
from geezkey.app.shortcuts_page import ShortcutsPage
from geezkey.core.config_manager import ConfigManager

APP_ID = "org.geezkey.GeezKey"


if HAS_ADW:

    class GeezKeyWindow(Adw.ApplicationWindow):
        """Adwaita-styled main application window."""

        def __init__(self, application: Adw.Application, **kwargs: Any) -> None:
            super().__init__(application=application, **kwargs)
            self.set_title("GeezKey")
            self.set_icon_name(APP_ID)
            self.set_default_size(1000, 700)
            self.set_size_request(360, 480)

            toolbar_view = Adw.ToolbarView()
            header = Adw.HeaderBar()

            brand_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            brand_box.set_valign(Gtk.Align.CENTER)
            header_logo = get_app_logo_image(24)
            header_logo.set_valign(Gtk.Align.CENTER)
            brand_box.append(header_logo)

            self.header_title_label = Gtk.Label(label="GeezKey")
            self.header_title_label.add_css_class("app-header-title")
            self.header_title_label.set_valign(Gtk.Align.CENTER)
            brand_box.append(self.header_title_label)

            getattr(header, "pack_start")(brand_box)

            stack = Adw.ViewStack()
            self.stack = stack
            config_manager = ConfigManager()
            self.config_manager = config_manager

            prefs = load_preferences(config_manager)
            apply_theme(prefs.get("theme", "system"))

            sm = Adw.StyleManager.get_default()
            sm.connect("notify::dark", lambda *_: self._update_theme_class())

            self._gnome_settings = None
            try:
                source = Gio.SettingsSchemaSource.get_default()
                if source and source.lookup("org.gnome.desktop.interface", True):
                    self._gnome_settings = Gio.Settings(schema_id="org.gnome.desktop.interface")

                    def _on_gnome_system_theme_changed(*_: Any) -> None:
                        current_prefs = load_preferences(self.config_manager)
                        if current_prefs.get("theme", "system") == "system":
                            apply_theme("system")
                            self._update_theme_class()

                    self._gnome_settings.connect("changed::color-scheme", _on_gnome_system_theme_changed)
                    self._gnome_settings.connect("changed::gtk-theme", _on_gnome_system_theme_changed)
            except Exception:
                self._gnome_settings = None

            self._update_theme_class()

            def on_layout_changed(layout_key: str) -> None:
                if hasattr(self, "layout_page") and hasattr(self.layout_page, "reload_layout"):
                    self.layout_page.reload_layout(layout_key)
                if hasattr(self, "assignments_page") and hasattr(self.assignments_page, "reload_layout"):
                    self.assignments_page.reload_layout(layout_key)
                if hasattr(self, "shortcuts_page") and hasattr(self.shortcuts_page, "reload_layout"):
                    self.shortcuts_page.reload_layout(layout_key)

            self.home_page = HomePage(
                config_manager=config_manager,
                on_layout_changed=on_layout_changed,
            )
            self.layout_page = LayoutPage(config_manager=config_manager)
            self.assignments_page = AssignmentsPage(config_manager=config_manager)
            self.shortcuts_page = ShortcutsPage(config_manager=config_manager)
            self.preferences_page = PreferencesPage(config_manager=config_manager)
            self.about_page = AboutPage()

            self.page_full_titles: dict[str, str] = {
                "home": "Home",
                "layout": "Keyboard Layout",
                "assignments": "Key Assignments",
                "shortcuts": "Shortcuts",
                "preferences": "Preferences",
                "about": "About",
            }

            self.page_short_titles: dict[str, str] = {
                "home": "Home",
                "layout": "Layout",
                "assignments": "Keys",
                "shortcuts": "Shortcuts",
                "preferences": "Prefs",
                "about": "About",
            }

            self._stack_pages = {}
            self._stack_pages["home"] = stack.add_titled_with_icon(
                self.home_page, "home", "Home", "user-home-symbolic"
            )
            self._stack_pages["layout"] = stack.add_titled_with_icon(
                self.layout_page, "layout", "Keyboard Layout", "input-keyboard-symbolic"
            )
            self._stack_pages["assignments"] = stack.add_titled_with_icon(
                self.assignments_page,
                "assignments",
                "Key Assignments",
                "accessories-character-map-symbolic",
            )
            self._stack_pages["shortcuts"] = stack.add_titled_with_icon(
                self.shortcuts_page,
                "shortcuts",
                "Shortcuts",
                "preferences-desktop-keyboard-shortcuts-symbolic",
            )
            self._stack_pages["preferences"] = stack.add_titled_with_icon(
                self.preferences_page,
                "preferences",
                "Preferences",
                "preferences-system-symbolic",
            )
            self._stack_pages["about"] = stack.add_titled_with_icon(
                self.about_page,
                "about",
                "About",
                "help-about-symbolic",
            )

            page_titles = self.page_full_titles

            self.switcher_title = Adw.ViewSwitcherTitle(stack=stack)
            self.switcher_title.set_property("title", "Home")
            header.set_title_widget(self.switcher_title)

            self.switcher_bar = Adw.ViewSwitcherBar(stack=stack)
            self.switcher_title.bind_property(
                "title-visible",
                self.switcher_bar,
                "reveal",
                GObject.BindingFlags.SYNC_CREATE,
            )

            self._previous_page = self.home_page
            self._switching = False

            def on_visible_child_changed(stk: Adw.ViewStack, _param: Any) -> None:
                if self._switching:
                    return

                new_child = stk.get_visible_child()
                child_name = stk.get_visible_child_name() or "home"
                page_title = page_titles.get(child_name, "GeezKey")
                self.switcher_title.set_property("title", page_title)

                if (
                    self._previous_page == self.assignments_page
                    and self.assignments_page.has_unsaved_changes()
                ):
                    self._switching = True
                    stk.set_visible_child(self.assignments_page)
                    self._switching = False

                    def on_discard() -> None:
                        self._previous_page = new_child
                        self._switching = True
                        stk.set_visible_child(new_child)
                        self._switching = False

                    self.assignments_page.prompt_unsaved_changes(
                        parent_window=self, on_discard=on_discard
                    )
                    return

                self._previous_page = new_child
                if new_child == self.layout_page and hasattr(self.layout_page, "reload_layout"):
                    self.layout_page.reload_layout()
                if (
                    new_child == self.assignments_page
                    and hasattr(self.assignments_page, "reload_layout")
                    and not self.assignments_page.has_unsaved_changes()
                ):
                    self.assignments_page.reload_layout()

            stack.connect("notify::visible-child", on_visible_child_changed)

            toolbar_view.add_top_bar(header)
            toolbar_view.add_bottom_bar(self.switcher_bar)

            self.toast_overlay = Adw.ToastOverlay()
            self.toast_overlay.set_child(stack)
            toolbar_view.set_content(self.toast_overlay)

            self.set_content(toolbar_view)

            try:
                bp_900 = Adw.Breakpoint.new(Adw.breakpoint_condition_parse("max-width: 900px"))
                bp_900.add_setter(self.header_title_label, "visible", False)
                self.add_breakpoint(bp_900)

                bp_640 = Adw.Breakpoint.new(Adw.breakpoint_condition_parse("max-width: 640px"))

                def _on_narrow_applied(*_: Any) -> None:
                    if hasattr(self.home_page, "set_narrow_mode"):
                        self.home_page.set_narrow_mode(True)
                    if hasattr(self.assignments_page, "set_narrow_mode"):
                        self.assignments_page.set_narrow_mode(True)

                def _on_narrow_unapplied(*_: Any) -> None:
                    if hasattr(self.home_page, "set_narrow_mode"):
                        self.home_page.set_narrow_mode(False)
                    if hasattr(self.assignments_page, "set_narrow_mode"):
                        self.assignments_page.set_narrow_mode(False)

                bp_640.connect("apply", _on_narrow_applied)
                bp_640.connect("unapply", _on_narrow_unapplied)
                self.add_breakpoint(bp_640)
            except Exception:
                pass

            def _on_realize(*_: Any) -> None:
                surface = self.get_surface()
                if surface is not None:
                    surface.connect("notify::width", lambda *_: self._on_window_resized())
                self._on_window_resized()

            self.connect("realize", _on_realize)
            self._on_window_resized()

            self._allow_close = False
            self.connect("close-request", self._on_close_request)

            key_ctrl = Gtk.EventControllerKey()
            key_ctrl.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            key_ctrl.connect("key-pressed", self._on_window_key_pressed)
            self.add_controller(key_ctrl)

        def _on_window_key_pressed(
            self, _ctrl: Gtk.EventControllerKey, keyval: int, _keycode: int, state: int
        ) -> bool:
            ctrl_held = bool(state & Gdk.ModifierType.CONTROL_MASK)
            if ctrl_held and keyval in (Gdk.KEY_s, Gdk.KEY_S):
                if (
                    hasattr(self, "stack")
                    and self.stack.get_visible_child() == self.assignments_page
                    and hasattr(self.assignments_page, "handle_save_shortcut")
                ):
                    return self.assignments_page.handle_save_shortcut()
            return False

        def _on_close_request(self, *_args: Any) -> bool:
            if getattr(self, "_allow_close", False):
                return False
            if (
                hasattr(self, "assignments_page")
                and self.assignments_page.has_unsaved_changes()
            ):
                def _do_close() -> None:
                    self._allow_close = True
                    self.close()

                self.assignments_page.prompt_unsaved_changes(
                    parent_window=self, on_discard=_do_close
                )
                return True
            return False

        def set_default_size(self, width: int, height: int) -> None:
            """Override set_default_size to dynamically update layout modes for new dimensions."""
            super().set_default_size(width, height)
            if hasattr(self, "switcher_bar") and hasattr(self, "_stack_pages"):
                self._on_window_resized()

        def _update_nav_titles(self, w: int) -> None:
            if not hasattr(self, "switcher_bar") or not hasattr(self, "_stack_pages"):
                return

            def find_buttons(widget: Gtk.Widget) -> list[Gtk.Widget]:
                btns = []
                if "ViewSwitcherButton" in type(widget).__name__:
                    btns.append(widget)
                c = widget.get_first_child()
                while c:
                    btns.extend(find_buttons(c))
                    c = c.get_next_sibling()
                return btns

            btns = find_buttons(self.switcher_bar)
            order = ["home", "layout", "assignments", "shortcuts", "preferences", "about"]
            for btn, k in zip(btns, order):
                btn.set_tooltip_text(self.page_full_titles.get(k, ""))

            if w < 480:
                for k, page in self._stack_pages.items():
                    page.set_title("")
                self.switcher_bar.add_css_class("icon-only")
            elif w < 900:
                for k, page in self._stack_pages.items():
                    page.set_title(self.page_short_titles.get(k, ""))
                self.switcher_bar.remove_css_class("icon-only")
            else:
                for k, page in self._stack_pages.items():
                    page.set_title(self.page_full_titles.get(k, ""))
                self.switcher_bar.remove_css_class("icon-only")

        def _on_window_resized(self, *_: Any) -> None:
            w = self.get_width()
            if w <= 0:
                w = self.get_default_size()[0]
            self._update_nav_titles(w)
            if hasattr(self.home_page, "set_narrow_mode"):
                self.home_page.set_narrow_mode(w < 640)
            if hasattr(self.assignments_page, "set_narrow_mode"):
                self.assignments_page.set_narrow_mode(w < 640)
            if hasattr(self.layout_page, "set_available_width"):
                self.layout_page.set_available_width(w)
            if hasattr(self.assignments_page, "set_available_width"):
                self.assignments_page.set_available_width(w)

        def add_toast(self, toast: Adw.Toast) -> None:
            """Display an in-app toast notification."""
            if hasattr(self, "toast_overlay"):
                self.toast_overlay.add_toast(toast)

        def _update_theme_class(self) -> None:
            """Synchronize 'dark' and 'light' CSS classes with current active color scheme."""
            try:
                sm = Adw.StyleManager.get_default()
                is_dark = sm.get_dark()
            except Exception:
                is_dark = False

            if is_dark:
                self.remove_css_class("light")
                self.add_css_class("dark")
            else:
                self.remove_css_class("dark")
                self.add_css_class("light")

    class GeezKeyApplication(Adw.Application):
        """Adwaita application shell."""

        def __init__(self) -> None:
            super().__init__(application_id=APP_ID)

        def do_activate(self) -> None:
            win = self.props.active_window
            if not win:
                win = GeezKeyWindow(application=self)
            win.present()

else:

    class GeezKeyWindow(Gtk.ApplicationWindow):
        """Plain GTK 4 main application window fallback."""

        def __init__(self, application: Gtk.Application, **kwargs: Any) -> None:
            super().__init__(application=application, **kwargs)
            self.set_title("GeezKey")
            self.set_icon_name(APP_ID)
            self.set_default_size(1000, 700)
            self.set_size_request(360, 480)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            header = Gtk.HeaderBar()

            brand_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            brand_box.set_valign(Gtk.Align.CENTER)
            header_logo = get_app_logo_image(24)
            header_logo.set_valign(Gtk.Align.CENTER)
            brand_box.append(header_logo)

            self.header_title_label = Gtk.Label(label="GeezKey")
            self.header_title_label.add_css_class("app-header-title")
            self.header_title_label.set_valign(Gtk.Align.CENTER)
            brand_box.append(self.header_title_label)

            getattr(header, "pack_start")(brand_box)

            stack = Gtk.Stack()
            self.stack = stack
            config_manager = ConfigManager()
            self.config_manager = config_manager

            prefs = load_preferences(config_manager)
            apply_theme(prefs.get("theme", "system"))

            settings = Gtk.Settings.get_default()
            if settings is not None:
                settings.connect("notify::gtk-application-prefer-dark-theme", lambda *_: self._update_theme_class())
                settings.connect("notify::gtk-theme-name", lambda *_: self._update_theme_class())

            self._gnome_settings = None
            try:
                source = Gio.SettingsSchemaSource.get_default()
                if source and source.lookup("org.gnome.desktop.interface", True):
                    self._gnome_settings = Gio.Settings(schema_id="org.gnome.desktop.interface")
                    def _on_gnome_system_theme_changed(*_: Any) -> None:
                        current_prefs = load_preferences(self.config_manager)
                        if current_prefs.get("theme", "system") == "system":
                            apply_theme("system")
                            self._update_theme_class()

                    self._gnome_settings.connect("changed::color-scheme", _on_gnome_system_theme_changed)
                    self._gnome_settings.connect("changed::gtk-theme", _on_gnome_system_theme_changed)
            except Exception:
                self._gnome_settings = None

            self._update_theme_class()

            def on_layout_changed(layout_key: str) -> None:
                if hasattr(self, "layout_page") and hasattr(self.layout_page, "reload_layout"):
                    self.layout_page.reload_layout(layout_key)
                if hasattr(self, "assignments_page") and hasattr(self.assignments_page, "reload_layout"):
                    self.assignments_page.reload_layout(layout_key)
                if hasattr(self, "shortcuts_page") and hasattr(self.shortcuts_page, "reload_layout"):
                    self.shortcuts_page.reload_layout(layout_key)

            self.home_page = HomePage(
                config_manager=config_manager,
                on_layout_changed=on_layout_changed,
            )
            self.layout_page = LayoutPage(config_manager=config_manager)
            self.assignments_page = AssignmentsPage(config_manager=config_manager)
            self.shortcuts_page = ShortcutsPage(config_manager=config_manager)
            self.preferences_page = PreferencesPage(config_manager=config_manager)
            self.about_page = AboutPage()

            stack.add_titled(self.home_page, "home", "Home")
            stack.add_titled(self.layout_page, "layout", "Keyboard Layout")
            stack.add_titled(self.assignments_page, "assignments", "Key Assignments")
            stack.add_titled(self.shortcuts_page, "shortcuts", "Shortcuts")
            stack.add_titled(self.preferences_page, "preferences", "Preferences")
            stack.add_titled(self.about_page, "about", "About")

            switcher = Gtk.StackSwitcher(stack=stack)
            scrolled_switcher = Gtk.ScrolledWindow()
            scrolled_switcher.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
            scrolled_switcher.set_child(switcher)
            scrolled_switcher.set_propagate_natural_width(True)
            header.set_title_widget(scrolled_switcher)

            self._previous_page = self.home_page
            self._switching = False

            def on_visible_child_changed(stk: Gtk.Stack, _param: Any) -> None:
                if self._switching:
                    return

                new_child = stk.get_visible_child()
                if (
                    self._previous_page == self.assignments_page
                    and self.assignments_page.has_unsaved_changes()
                ):
                    self._switching = True
                    stk.set_visible_child(self.assignments_page)
                    self._switching = False

                    def on_discard() -> None:
                        self._previous_page = new_child
                        self._switching = True
                        stk.set_visible_child(new_child)
                        self._switching = False

                    self.assignments_page.prompt_unsaved_changes(
                        parent_window=self, on_discard=on_discard
                    )
                    return

                self._previous_page = new_child
                if new_child == self.layout_page and hasattr(self.layout_page, "reload_layout"):
                    self.layout_page.reload_layout()
                if (
                    new_child == self.assignments_page
                    and hasattr(self.assignments_page, "reload_layout")
                    and not self.assignments_page.has_unsaved_changes()
                ):
                    self.assignments_page.reload_layout()

            stack.connect("notify::visible-child", on_visible_child_changed)

            box.append(header)
            box.append(stack)

            self.set_child(box)

            def on_notify_surface(w: Gtk.Window, _param: Any) -> None:
                surf = w.get_surface()
                if surf is not None:
                    def on_width(s: Any, _p: Any) -> None:
                        if hasattr(self, "header_title_label"):
                            self.header_title_label.set_visible(w.get_width() >= 900)
                    surf.connect("notify::width", on_width)
                    if hasattr(self, "header_title_label"):
                        self.header_title_label.set_visible(w.get_width() >= 900)

            self.connect("notify::surface", on_notify_surface)

        def _update_theme_class(self) -> None:
            """Synchronize 'dark' and 'light' CSS classes with current active color scheme."""
            is_dark = is_dark_mode_active()
            if is_dark:
                self.remove_css_class("light")
                self.add_css_class("dark")
            else:
                self.remove_css_class("dark")
                self.add_css_class("light")

    class GeezKeyApplication(Gtk.Application):
        """Plain GTK 4 application shell fallback."""

        def __init__(self) -> None:
            super().__init__(application_id=APP_ID)

        def do_activate(self) -> None:
            win = self.props.active_window
            if not win:
                win = GeezKeyWindow(application=self)
            win.present()


def create_application() -> GeezKeyApplication:
    """Create and return the application instance."""
    return GeezKeyApplication()
