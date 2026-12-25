"""Keep GTK widget construction behind a usable display check."""

import pytest


def pytest_addoption(parser):
    parser.addoption("--require-gtk", action="store_true",
                     help="Fail widget tests if GTK cannot connect to a display")


def pytest_runtest_setup(item):
    if item.get_closest_marker("gtk") is None:
        return

    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Gdk", "4.0")
    from gi.repository import Gdk, Gtk

    # PyGObject can report successful initialization without opening a display.
    if not Gtk.init_check() or Gdk.Display.get_default() is None:
        if item.config.getoption("--require-gtk"):
            pytest.fail("GTK could not open the required display")
        pytest.skip("GTK needs a display. Run under Xvfb or a graphical session.")
