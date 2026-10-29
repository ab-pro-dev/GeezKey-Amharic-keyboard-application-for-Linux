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

from geezkey.app.home_page import HomePage
from geezkey.app.layout_page import LayoutPage
from geezkey.core.config_manager import ConfigManager

APP_ID = "org.geezkey.GeezKey"


if HAS_ADW:

    class GeezKeyWindow(Adw.ApplicationWindow):
        """Adwaita-styled main application window."""

        def __init__(self, application: Adw.Application, **kwargs: Any) -> None:
            super().__init__(application=application, **kwargs)
            self.set_title("GeezKey")
            self.set_default_size(780, 580)

            toolbar_view = Adw.ToolbarView()
            header = Adw.HeaderBar()

            stack = Adw.ViewStack()
            config_dir = Path.home() / ".config" / "geezkey"
            config_manager = ConfigManager(config_dir)

            self.home_page = HomePage(config_manager=config_manager)
            self.layout_page = LayoutPage(config_manager=config_manager)

            stack.add_titled_with_icon(
                self.home_page, "home", "Home", "user-home-symbolic"
            )
            stack.add_titled_with_icon(
                self.layout_page, "layout", "Keyboard Layout", "input-keyboard-symbolic"
            )

            switcher = Adw.ViewSwitcher(stack=stack)
            switcher.set_policy(Adw.ViewSwitcherPolicy.WIDE)
            header.set_title_widget(switcher)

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
            self.set_default_size(780, 580)

            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            header = Gtk.HeaderBar()

            stack = Gtk.Stack()
            config_dir = Path.home() / ".config" / "geezkey"
            config_manager = ConfigManager(config_dir)

            self.home_page = HomePage(config_manager=config_manager)
            self.layout_page = LayoutPage(config_manager=config_manager)

            stack.add_titled(self.home_page, "home", "Home")
            stack.add_titled(self.layout_page, "layout", "Keyboard Layout")

            switcher = Gtk.StackSwitcher(stack=stack)
            header.set_title_widget(switcher)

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
