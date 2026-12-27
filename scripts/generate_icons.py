#!/usr/bin/env python3
"""Export the shared SVG to the website and Linux icon sets using librsvg."""

from pathlib import Path
from shutil import copyfile

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf

REPO_DIR = Path(__file__).resolve().parent.parent
SOURCE_PATH = REPO_DIR / "Icon" / "geezkey.svg"
SIZES = (16, 24, 32, 48, 64, 128, 256, 512)
NAMES = ("geezkey.png", "org.geezkey.GeezKey.png")


def main() -> None:
    bundled = REPO_DIR / "src" / "geezkey" / "data" / "icons"
    packaging = REPO_DIR / "packaging" / "icons"
    for size in SIZES:
        icon = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(SOURCE_PATH), size, size, True)
        for root in (packaging, bundled):
            target = root / "hicolor" / f"{size}x{size}" / "apps"
            target.mkdir(parents=True, exist_ok=True)
            for name in NAMES:
                icon.savev(str(target / name), "png", [], [])
                if size == 512:
                    copyfile(target / name, root / name)
        if size == 128:
            copyfile(bundled / "hicolor/128x128/apps/geezkey.png", bundled / "geezkey_128.png")

    website = REPO_DIR / "website" / "assets"
    if website.is_dir():
        copyfile(SOURCE_PATH, website / "mark.svg")


if __name__ == "__main__":
    main()
