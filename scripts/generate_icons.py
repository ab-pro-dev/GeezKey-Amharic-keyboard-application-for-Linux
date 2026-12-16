#!/usr/bin/env python3
"""Generate standard FreeDesktop and packaging icons from the source emblem."""

from __future__ import annotations

from collections import deque
from pathlib import Path
import sys

from PIL import Image, ImageFilter
import numpy as np

REPO_DIR = Path(__file__).resolve().parent.parent
SOURCE_PATH = REPO_DIR / "Icon" / "Geez Keyboard Linux Emblem.png"

SIZES = [16, 24, 32, 48, 64, 128, 256, 512]


def generate_transparent_emblem(source_path: Path) -> Image.Image:
    """Load source emblem, make outer background transparent, and center in square canvas."""
    orig = Image.open(source_path).convert("RGB")
    arr = np.array(orig)
    bg = np.array([252, 248, 247], dtype=float)
    dist = np.sqrt(np.sum((arr.astype(float) - bg) ** 2, axis=2))

    # Flood-fill outer background starting from the 4 corners
    visited = np.zeros(dist.shape, dtype=bool)
    q = deque([
        (0, 0),
        (0, orig.width - 1),
        (orig.height - 1, 0),
        (orig.height - 1, orig.width - 1),
    ])
    for y, x in q:
        visited[y, x] = True

    tol = 16.0
    while q:
        y, x = q.popleft()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < orig.height and 0 <= nx < orig.width and not visited[ny, nx]:
                if dist[ny, nx] <= tol:
                    visited[ny, nx] = True
                    q.append((ny, nx))

    # Binary mask of the emblem
    mask = Image.fromarray((~visited * 255).astype(np.uint8))
    # Smooth edges with slight blur for antialiasing
    smooth_mask = mask.filter(ImageFilter.GaussianBlur(radius=1.2))

    # Apply alpha mask
    rgba = orig.convert("RGBA")
    rgba.putalpha(smooth_mask)

    # Crop to bounding box
    bbox = smooth_mask.getbbox()
    if bbox is None:
        raise ValueError("Failed to find emblem bounding box.")
    cropped = rgba.crop(bbox)

    # Center in a square canvas with 5% padding
    max_dim = max(cropped.width, cropped.height)
    pad = int(max_dim * 0.05)
    canvas_size = max_dim + 2 * pad
    canvas = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    paste_x = (canvas_size - cropped.width) // 2
    paste_y = (canvas_size - cropped.height) // 2
    canvas.paste(cropped, (paste_x, paste_y), cropped)
    return canvas


def main() -> None:
    if not SOURCE_PATH.is_file():
        print(f"Error: source image not found at {SOURCE_PATH}", file=sys.stderr)
        sys.exit(1)

    print(f"Loading source emblem from {SOURCE_PATH}...")
    canvas = generate_transparent_emblem(SOURCE_PATH)

    packaging_icons_dir = REPO_DIR / "packaging" / "icons"
    bundled_icons_dir = REPO_DIR / "src" / "geezkey" / "data" / "icons"

    packaging_icons_dir.mkdir(parents=True, exist_ok=True)
    bundled_icons_dir.mkdir(parents=True, exist_ok=True)

    for size in SIZES:
        dim = f"{size}x{size}"
        resized = canvas.resize((size, size), Image.Resampling.LANCZOS)

        # 1. Packaging hicolor directories
        pkg_hicolor = packaging_icons_dir / "hicolor" / dim / "apps"
        pkg_hicolor.mkdir(parents=True, exist_ok=True)
        pkg_file = pkg_hicolor / "geezkey.png"
        resized.save(pkg_file, optimize=True)

        # Also save org.geezkey.GeezKey.png
        pkg_app_id_file = pkg_hicolor / "org.geezkey.GeezKey.png"
        resized.save(pkg_app_id_file, optimize=True)

        # 2. Bundled package hicolor directories
        bnd_hicolor = bundled_icons_dir / "hicolor" / dim / "apps"
        bnd_hicolor.mkdir(parents=True, exist_ok=True)
        bnd_file = bnd_hicolor / "geezkey.png"
        resized.save(bnd_file, optimize=True)
        bnd_app_id_file = bnd_hicolor / "org.geezkey.GeezKey.png"
        resized.save(bnd_app_id_file, optimize=True)

        print(f"Generated {dim} icons -> {pkg_file}")

    # Pixmap icon (512x512)
    pixmap_file = packaging_icons_dir / "geezkey.png"
    canvas.resize((512, 512), Image.Resampling.LANCZOS).save(pixmap_file, optimize=True)
    pixmap_app_id = packaging_icons_dir / "org.geezkey.GeezKey.png"
    canvas.resize((512, 512), Image.Resampling.LANCZOS).save(pixmap_app_id, optimize=True)

    # Bundled root icons
    bundled_root = bundled_icons_dir / "geezkey.png"
    canvas.resize((512, 512), Image.Resampling.LANCZOS).save(bundled_root, optimize=True)
    bundled_app_id = bundled_icons_dir / "org.geezkey.GeezKey.png"
    canvas.resize((512, 512), Image.Resampling.LANCZOS).save(bundled_app_id, optimize=True)

    bundled_128 = bundled_icons_dir / "geezkey_128.png"
    canvas.resize((128, 128), Image.Resampling.LANCZOS).save(bundled_128, optimize=True)

    print("Icon generation complete.")


if __name__ == "__main__":
    main()
