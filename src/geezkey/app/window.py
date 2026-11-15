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

from gi.repository import Gtk

from geezkey.app.about_page import AboutPage
from geezkey.app.assignments_page import AssignmentsPage
from geezkey.app.home_page import HomePage
from geezkey.app.layout_page import LayoutPage
from geezkey.app.preferences_page import (
    PreferencesPage,
    apply_theme,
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
            self.set_default_size(1100, 780)

            toolbar_view = Adw.ToolbarView()
            header = Adw.HeaderBar()

            stack = Adw.ViewStack()
            config_dir = Path.home() / ".config" / "geezkey"
            config_manager = ConfigManager(config_dir)

            prefs = load_preferences(config_manager)
            apply_theme(prefs.get("theme", "system"))

            def on_layout_changed(layout_key: str) -> None:
                if hasattr(self, "layout_page") and hasattr(self.layout_page, "reload_layout"):
                    self.layout_page.reload_layout(layout_key)
                if hasattr(self, "assignments_page") and hasattr(self.assignments_page, "reload_layout"):
                    self.assignments_page.reload_layout(layout_key)

            self.home_page = HomePage(
                config_manager=config_manager,
                on_layout_changed=on_layout_changed,
            )
            self.layout_page = LayoutPage(config_manager=config_manager)
            self.assignments_page = AssignmentsPage(config_manager=config_manager)
            self.shortcuts_page = ShortcutsPage(config_manager=config_manager)
            self.preferences_page = PreferencesPage(config_manager=config_manager)
            self.about_page = AboutPage()

            stack.add_titled_with_icon(
                self.home_page, "home", "Home", "user-home-symbolic"
            )
            stack.add_titled_with_icon(
                self.layout_page, "layout", "Keyboard Layout", "input-keyboard-symbolic"
            )
            stack.add_titled_with_icon(
                self.assignments_page,
                "assignments",
                "Key Assignments",
                "accessories-character-map-symbolic",
            )
            stack.add_titled_with_icon(
                self.shortcuts_page,
                "shortcuts",
                "Shortcuts",
                "preferences-desktop-keyboard-shortcuts-symbolic",
            )
            stack.add_titled_with_icon(
                self.preferences_page,
                "preferences",
                "Preferences",
                "preferences-system-symbolic",
            )
            stack.add_titled_with_icon(
                self.about_page,
                "about",
                "About",
                "help-about-symbolic",
            )

            switcher = Adw.ViewSwitcher(stack=stack)
            switcher.set_policy(Adw.ViewSwitcherPolicy.WIDE)
            header.set_title_widget(switcher)

            self._previous_page = self.home_page
            self._switching = False

            def on_visible_child_changed(stk: Adw.ViewStack, _param: Any) -> None:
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

            toolbar_view.add_top_bar(header)
            toolbar_view.set_content(stack)

            self.set_content(toolbar_view)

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
            self.set_default_size(1100, 780)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            header = Gtk.HeaderBar()

            stack = Gtk.Stack()
            config_dir = Path.home() / ".config" / "geezkey"
            config_manager = ConfigManager(config_dir)

            prefs = load_preferences(config_manager)
            apply_theme(prefs.get("theme", "system"))

            def on_layout_changed(layout_key: str) -> None:
                if hasattr(self, "layout_page") and hasattr(self.layout_page, "reload_layout"):
                    self.layout_page.reload_layout(layout_key)
                if hasattr(self, "assignments_page") and hasattr(self.assignments_page, "reload_layout"):
                    self.assignments_page.reload_layout(layout_key)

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
            header.set_title_widget(switcher)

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
