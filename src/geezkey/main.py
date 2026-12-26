"""Main entry point for GeezKey desktop application."""

from __future__ import annotations

import logging
from pathlib import Path
import sys
from typing import Any, Sequence

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
try:
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    HAS_ADW = True
except (ValueError, ImportError):
    HAS_ADW = False

from gi.repository import Gdk, Gio, GLib, Gtk

from geezkey.app.window import GeezKeyWindow

logger = logging.getLogger(__name__)

APP_ID = "org.geezkey.GeezKey"


def parse_minimized_flag(argv: Sequence[str]) -> bool:
    """Pure helper to check if --minimized or -m is present in arguments."""
    return "--minimized" in argv or "-m" in argv


BaseApp = Adw.Application if HAS_ADW else Gtk.Application


class GeezKeyApplication(BaseApp):
    """Application shell for GeezKey supporting minimized startup."""

    def __init__(self, application_id: str = APP_ID, **kwargs: Any) -> None:
        super().__init__(application_id=application_id, **kwargs)
        self._start_minimized: bool = False
        self.add_main_option(
            "minimized",
            ord("m"),
            GLib.OptionFlags.NONE,
            GLib.OptionArg.NONE,
            "Start minimized in background without presenting window",
            None,
        )

        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_: self.quit())
        self.add_action(quit_action)
        self.set_accels_for_action("app.quit", ["<Control>q"])

    def do_handle_local_options(self, options: GLib.VariantDict) -> int:
        if options.contains("minimized"):
            self._start_minimized = True
        return -1

    def do_startup(self) -> None:
        if HAS_ADW:
            Adw.Application.do_startup(self)
        else:
            Gtk.Application.do_startup(self)

        try:
            display = Gdk.Display.get_default()
            if display is not None:
                theme = Gtk.IconTheme.get_for_display(display)
                icons_dir = Path(__file__).resolve().parent / "data" / "icons"
                if icons_dir.is_dir():
                    theme.add_search_path(str(icons_dir))

                css_file = Path(__file__).resolve().parent / "app" / "style.css"
                if css_file.is_file():
                    provider = Gtk.CssProvider()
                    # Older GTK 4 releases cannot parse prefers-color-scheme.
                    if HAS_ADW:
                        css = css_file.read_bytes()

                        def update_palette(manager: Adw.StyleManager, *_args: object) -> None:
                            palette = b"indigo_text_dark" if manager.get_dark() else b"indigo_text_light"
                            provider.load_from_data(css + b"\n@define-color indigo_text @" + palette + b";")

                        manager = Adw.StyleManager.get_default()
                        update_palette(manager)
                        manager.connect("notify::dark", update_palette)
                    else:
                        provider.load_from_path(str(css_file))
                    Gtk.StyleContext.add_provider_for_display(
                        display,
                        provider,
                        Gtk.STYLE_PROVIDER_PRIORITY_USER,
                    )
        except Exception:
            pass

        GLib.set_application_name("GeezKey")
        try:
            Gtk.Window.set_default_icon_name(APP_ID)
        except Exception:
            pass

        try:
            from geezkey.core.config_manager import ConfigManager
            from geezkey.core.layout_manager import (
                ensure_private_permissions,
                migrate_to_vowel,
                tidy_preferences,
            )

            cm = ConfigManager()
            migrate_to_vowel(cm)
            tidy_preferences(cm)
            ensure_private_permissions(cm)
        except Exception as exc:
            logger.warning(
                "Startup migration/tidy failed (%s)",
                type(exc).__name__,
            )

    def do_activate(self) -> None:
        if self._start_minimized:
            self._start_minimized = False
            self.hold()
            return

        win = self.props.active_window
        if not win:
            win = GeezKeyWindow(application=self)
        win.present()


def create_application() -> GeezKeyApplication:
    """Create and return the application instance."""
    return GeezKeyApplication()


def main(argv: Sequence[str] | None = None, config_dir: Path | None = None) -> int:
    if argv is None:
        argv = sys.argv

    if "--diagnose" in argv:
        from geezkey.diagnostics import run_diagnostics

        return run_diagnostics(argv)

    if not HAS_ADW:
        print("Please install libadwaita", file=sys.stderr)
        return 1

    if "--install-vowel-layout" in argv:
        from pathlib import Path
        from geezkey.core.config_manager import ConfigManager, get_user_config_dir
        from geezkey.core.layout_manager import install_bundled_v2_layout

        target_dir = config_dir or get_user_config_dir()
        cm = ConfigManager(target_dir)
        ok, msg = install_bundled_v2_layout(cm)
        print(msg)
        return 0 if ok else 1

    app = create_application()
    return app.run(list(argv))


if __name__ == "__main__":
    sys.exit(main())
