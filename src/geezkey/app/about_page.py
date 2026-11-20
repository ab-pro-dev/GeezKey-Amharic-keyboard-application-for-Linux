"""About page displaying application metadata, version, license, and links."""

from __future__ import annotations

from pathlib import Path
import tomllib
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

APP_NAME = "GeezKey"
APP_DESCRIPTION = (
    "Input method and layout engine for Amharic and other Ethiopic scripts on Linux."
)
GITHUB_URL = (
    "https://github.com/ab-pro-dev/GeezKey-Amharic-keyboard-application-for-Linux"
)
LICENSE_NAME = "MIT"
LICENSE_TEXT_REF = "See the LICENSE file in the project repository for full terms."


def get_app_version(pyproject_path: Path | None = None) -> str:
    """Read application version from pyproject.toml or package metadata.

    Returns the version string or 'unknown' if missing or unparseable. Never raises.
    """
    if pyproject_path is not None:
        if not pyproject_path.is_file():
            return "unknown"
        try:
            with open(pyproject_path, "rb") as f:
                data = tomllib.load(f)
                if isinstance(data, dict):
                    version = data.get("project", {}).get("version")
                    if isinstance(version, str) and version.strip():
                        return version.strip()
        except Exception:
            pass
        return "unknown"

    # Default: check repo pyproject.toml if present (dev mode)
    repo_pyproject = Path(__file__).resolve().parents[3] / "pyproject.toml"
    if repo_pyproject.is_file():
        try:
            with open(repo_pyproject, "rb") as f:
                data = tomllib.load(f)
                if isinstance(data, dict):
                    version = data.get("project", {}).get("version")
                    if isinstance(version, str) and version.strip():
                        return version.strip()
        except Exception:
            pass

    # Fall back to importlib.metadata for installed package
    try:
        from importlib.metadata import version
        return version("geezkey")
    except Exception:
        pass

    return "unknown"


def get_app_logo_image(pixel_size: int = 128) -> Gtk.Image:
    """Return a Gtk.Image displaying the GeezKey application logo."""
    try:
        from gi.repository import Gdk
        display = Gdk.Display.get_default()
        if display is not None:
            theme = Gtk.IconTheme.get_for_display(display)
            for icon_name in ("org.geezkey.GeezKey", "geezkey"):
                if theme.has_icon(icon_name):
                    img = Gtk.Image.new_from_icon_name(icon_name)
                    img.set_pixel_size(pixel_size)
                    return img
    except Exception:
        pass

    candidates = [
        Path(__file__).resolve().parents[1] / "data" / "icons" / "org.geezkey.GeezKey.png",
        Path(__file__).resolve().parents[1] / "data" / "icons" / "hicolor" / "128x128" / "apps" / "org.geezkey.GeezKey.png",
        Path(__file__).resolve().parents[3] / "packaging" / "icons" / "hicolor" / "128x128" / "apps" / "org.geezkey.GeezKey.png",
        Path(__file__).resolve().parents[1] / "data" / "icons" / "geezkey_128.png",
        Path(__file__).resolve().parents[1] / "data" / "icons" / "geezkey.png",
        Path(__file__).resolve().parents[1] / "data" / "icons" / "hicolor" / "128x128" / "apps" / "geezkey.png",
        Path(__file__).resolve().parents[3] / "packaging" / "icons" / "hicolor" / "128x128" / "apps" / "geezkey.png",
        Path(__file__).resolve().parents[3] / "Icon" / "Geez Keyboard Linux Emblem.png",
    ]
    for candidate in candidates:
        if candidate.is_file():
            img = Gtk.Image.new_from_file(str(candidate))
            img.set_pixel_size(pixel_size)
            return img

    img = Gtk.Image.new_from_icon_name("input-keyboard-symbolic")
    img.set_pixel_size(pixel_size)
    return img


if HAS_ADW:

    class AboutPage(Adw.PreferencesPage):
        """About page implemented with Libadwaita."""

        def __init__(self, **kwargs: Any) -> None:
            super().__init__(**kwargs)
            self.set_title("About")
            self._build_ui()

        def _build_ui(self) -> None:
            version = get_app_version()

            # Group 0: Application Branding Header
            header_group = Adw.PreferencesGroup()
            logo_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            logo_box.set_halign(Gtk.Align.CENTER)
            logo_box.set_margin_top(16)
            logo_box.set_margin_bottom(8)
            logo_img = get_app_logo_image(128)
            logo_box.append(logo_img)
            header_group.add(logo_box)
            self.add(header_group)

            # Group 1: Application Information
            app_group = Adw.PreferencesGroup(
                title=APP_NAME,
                description=APP_DESCRIPTION,
            )

            row_version = Adw.ActionRow(
                title="Version",
                subtitle=version,
            )
            row_version.set_use_markup(False)
            app_group.add(row_version)

            row_license = Adw.ActionRow(
                title="License",
                subtitle=f"{LICENSE_NAME} License — {LICENSE_TEXT_REF}",
            )
            row_license.set_use_markup(False)
            app_group.add(row_license)
            self.add(app_group)

            # Group 2: Project Links
            links_group = Adw.PreferencesGroup(
                title="Project Links",
                description="Source code and repository",
            )

            row_repo = Adw.ActionRow(
                title="GitHub Repository",
                subtitle=GITHUB_URL,
            )
            row_repo.set_use_markup(False)

            link_btn = Gtk.LinkButton(uri=GITHUB_URL, label="Open GitHub")
            link_btn.set_valign(Gtk.Align.CENTER)
            row_repo.add_suffix(link_btn)

            links_group.add(row_repo)
            self.add(links_group)

else:

    class AboutPage(Gtk.Box):
        """About page fallback for plain GTK 4."""

        def __init__(self, **kwargs: Any) -> None:
            super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=16, **kwargs)
            self.set_margin_top(24)
            self.set_margin_bottom(24)
            self.set_margin_start(24)
            self.set_margin_end(24)
            self._build_ui()

        def _build_ui(self) -> None:
            version = get_app_version()

            logo_img = get_app_logo_image(96)
            logo_img.set_halign(Gtk.Align.START)
            self.append(logo_img)

            title = Gtk.Label(label=APP_NAME, halign=Gtk.Align.START)
            title.add_css_class("title-1")
            self.append(title)

            desc = Gtk.Label(label=APP_DESCRIPTION, halign=Gtk.Align.START)
            desc.set_wrap(True)
            self.append(desc)

            v_lbl = Gtk.Label(
                label=f"Version: {version}",
                halign=Gtk.Align.START,
            )
            self.append(v_lbl)

            lic_lbl = Gtk.Label(
                label=f"License: {LICENSE_NAME} ({LICENSE_TEXT_REF})",
                halign=Gtk.Align.START,
            )
            lic_lbl.set_wrap(True)
            self.append(lic_lbl)

            btn = Gtk.LinkButton(uri=GITHUB_URL, label="GitHub Repository")
            btn.set_halign(Gtk.Align.START)
            self.append(btn)
