"""Main entry point for GeezKey desktop application."""

from __future__ import annotations

import sys
from typing import Any, Sequence

import gi

gi.require_version("Gtk", "4.0")
try:
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    HAS_ADW = True
except (ValueError, ImportError):
    HAS_ADW = False

from gi.repository import Gio, GLib, Gtk

from geezkey.app.window import GeezKeyWindow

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
        super().do_startup()
        from pathlib import Path
        from geezkey.core.config_manager import ConfigManager
        from geezkey.core.layout_manager import migrate_to_vowel

        cm = ConfigManager(Path.home() / ".config" / "geezkey")
        migrate_to_vowel(cm)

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

    if "--install-vowel-layout" in argv:
        from pathlib import Path
        from geezkey.core.config_manager import ConfigManager
        from geezkey.core.layout_manager import install_bundled_v2_layout

        target_dir = config_dir or (Path.home() / ".config" / "geezkey")
        cm = ConfigManager(target_dir)
        ok, msg = install_bundled_v2_layout(cm)
        print(msg)
        return 0 if ok else 1

    app = create_application()
    return app.run(list(argv))


if __name__ == "__main__":
    sys.exit(main())
