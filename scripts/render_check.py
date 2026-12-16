#!/usr/bin/env python3
"""Deterministic pixel proof renderer and contrast verification for GeezKey."""

from __future__ import annotations

import os
from pathlib import Path
import sys

# Ensure local source tree is prioritized over installed system packages
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

if "GSK_RENDERER" not in os.environ:
    os.environ["GSK_RENDERER"] = "cairo"

import gi

gi.require_version("Gtk", "4.0")
try:
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    HAS_ADW = True
except (ValueError, ImportError):
    HAS_ADW = False

from gi.repository import Gio, GLib, Gtk
from PIL import Image

from geezkey.app.preferences_page import apply_theme
from geezkey.app.window import GeezKeyWindow
from geezkey.main import GeezKeyApplication

INDIGO_RGB = (79, 70, 229)  # #4F46E5
WHITE_RGB = (255, 255, 255)


def calc_luminance(rgb: tuple[int, int, int]) -> float:
    """Calculate relative perceived luminance from RGB (0..255)."""
    r, g, b = rgb[0] / 255.0, rgb[1] / 255.0, rgb[2] / 255.0
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def color_dist(c1: tuple[int, ...], c2: tuple[int, ...]) -> float:
    """Chebyshev / max channel distance between two RGB colors."""
    return max(abs(c1[0] - c2[0]), abs(c1[1] - c2[1]), abs(c1[2] - c2[2]))


def find_widget_by_type(parent: Gtk.Widget, target_type: type) -> Gtk.Widget | None:
    """Depth-first search for a widget instance of target_type."""
    if isinstance(parent, target_type):
        return parent
    child = parent.get_first_child() if hasattr(parent, "get_first_child") else None
    while child:
        found = find_widget_by_type(child, target_type)
        if found is not None:
            return found
        child = child.get_next_sibling()
    return None


def render_snapshot(theme: str, output_path: Path) -> dict[str, Any]:
    """Render GeezKey window offscreen in specified theme with About tab active."""
    app_id = f"org.geezkey.RenderCheck.{theme}"
    app = GeezKeyApplication(application_id=app_id, flags=Gio.ApplicationFlags.NON_UNIQUE)
    results: dict[str, Any] = {}

    def on_activate(app_instance: Gtk.Application) -> None:
        apply_theme(theme)
        win = GeezKeyWindow(application=app_instance)
        apply_theme(theme)
        win.present()

        # Switch to About tab
        if HAS_ADW:
            stack = find_widget_by_type(win, Adw.ViewStack)
        else:
            stack = find_widget_by_type(win, Gtk.Stack)

        if stack is not None:
            stack.set_visible_child_name("about")

        def perform_capture() -> bool:
            w = win.get_width()
            h = win.get_height()
            paintable = Gtk.WidgetPaintable.new(win)
            snapshot = Gtk.Snapshot()
            paintable.snapshot(snapshot, w, h)
            node = snapshot.to_node()
            renderer = win.get_native().get_renderer()
            texture = renderer.render_texture(node, None)
            texture.save_to_png(str(output_path))

            # Locate checked switcher button
            if HAS_ADW:
                switcher = find_widget_by_type(win, Adw.ViewSwitcher)
            else:
                switcher = find_widget_by_type(win, Gtk.StackSwitcher)

            btn_bounds = None
            if switcher is not None:
                btn = switcher.get_first_child()
                while btn:
                    if btn.get_state_flags() & Gtk.StateFlags.CHECKED:
                        ok, bounds = btn.compute_bounds(win)
                        if ok:
                            btn_bounds = (
                                int(bounds.origin.x),
                                int(bounds.origin.y),
                                int(bounds.size.width),
                                int(bounds.size.height),
                            )
                        break
                    btn = btn.get_next_sibling()

            results["bounds"] = btn_bounds
            app_instance.quit()
            return False

        GLib.timeout_add(300, perform_capture)

    app.connect("activate", on_activate)
    app.run(["render_check"])
    return results


def analyze_image(
    image_path: Path, btn_bounds: tuple[int, int, int, int] | None
) -> dict[str, Any]:
    """Measure colors and luminance from the rendered window image."""
    im = Image.open(image_path).convert("RGBA")

    # Sample window content background at (200, 300)
    win_bg_pixel = im.getpixel((200, 300))[:3]
    win_bg_lum = calc_luminance(win_bg_pixel)

    # Sample card / group background at (550, 350)
    card_pixel = im.getpixel((550, 350))[:3]
    card_lum = calc_luminance(card_pixel)

    # Analyze selected tab button
    if btn_bounds is None:
        btn_bounds = (844, 9, 145, 30)
    bx, by, bw, bh = btn_bounds
    btn_crop = im.crop((bx, by, bx + bw, by + bh))

    colors = btn_crop.getcolors(bw * bh) or []
    # Count indigo pixels (within 24 per channel of #4F46E5)
    indigo_count = sum(
        count for count, col in colors if color_dist(col[:3], INDIGO_RGB) <= 24
    )
    # Find most prominent indigo color
    indigo_dominant = None
    max_indigo_count = 0
    for count, col in colors:
        if color_dist(col[:3], INDIGO_RGB) <= 24 and count > max_indigo_count:
            max_indigo_count = count
            indigo_dominant = col[:3]

    # Count white / near-white pixels (within 20 per channel of #FFFFFF)
    white_count = sum(
        count for count, col in colors if color_dist(col[:3], WHITE_RGB) <= 20
    )
    white_dominant = None
    max_white_count = 0
    for count, col in colors:
        if color_dist(col[:3], WHITE_RGB) <= 20 and count > max_white_count:
            max_white_count = count
            white_dominant = col[:3]

    return {
        "win_bg_rgb": win_bg_pixel,
        "win_bg_lum": win_bg_lum,
        "card_rgb": card_pixel,
        "card_lum": card_lum,
        "indigo_count": indigo_count,
        "indigo_rgb": indigo_dominant,
        "white_count": white_count,
        "white_rgb": white_dominant,
    }


def main() -> int:
    dark_png = Path("/tmp/geezkey-dark.png")
    light_png = Path("/tmp/geezkey-light.png")

    print("=== Rendering GeezKey Windows (Dark and Light) ===")
    dark_meta = render_snapshot("dark", dark_png)
    print(f"Dark mode rendered to {dark_png} (bounds: {dark_meta.get('bounds')})")

    light_meta = render_snapshot("light", light_png)
    print(f"Light mode rendered to {light_png} (bounds: {light_meta.get('bounds')})")

    print("\n=== Measuring Pixel Values and Contrast ===")
    dark_data = analyze_image(dark_png, dark_meta.get("bounds"))
    light_data = analyze_image(light_png, light_meta.get("bounds"))

    print(
        f"Dark Mode:\n"
        f"  Window Background RGB: {dark_data['win_bg_rgb']} (luminance: {dark_data['win_bg_lum']:.4f})\n"
        f"  Card/Group Background RGB: {dark_data['card_rgb']} (luminance: {dark_data['card_lum']:.4f})\n"
        f"  Selected Tab Dominant Indigo RGB: {dark_data['indigo_rgb']} ({dark_data['indigo_count']} px)\n"
        f"  Selected Tab Dominant White Label RGB: {dark_data['white_rgb']} ({dark_data['white_count']} px)"
    )

    print(
        f"Light Mode:\n"
        f"  Window Background RGB: {light_data['win_bg_rgb']} (luminance: {light_data['win_bg_lum']:.4f})\n"
        f"  Card/Group Background RGB: {light_data['card_rgb']} (luminance: {light_data['card_lum']:.4f})\n"
        f"  Selected Tab Dominant Indigo RGB: {light_data['indigo_rgb']} ({light_data['indigo_count']} px)\n"
        f"  Selected Tab Dominant White Label RGB: {light_data['white_rgb']} ({light_data['white_count']} px)"
    )

    print("\n=== Asserting Contrast and Color Rules ===")
    errors: list[str] = []

    # Dark mode assertions
    if dark_data["win_bg_lum"] >= 0.30:
        errors.append(
            f"Dark mode window background luminance {dark_data['win_bg_lum']:.4f} is not < 0.30"
        )
    if dark_data["indigo_count"] < 100:
        errors.append(
            f"Dark mode selected tab lacks indigo background ({dark_data['indigo_count']} px)"
        )
    if dark_data["white_count"] < 10:
        errors.append(
            f"Dark mode selected tab lacks white text/icon ({dark_data['white_count']} px)"
        )

    # Light mode assertions
    if light_data["win_bg_lum"] <= 0.70:
        errors.append(
            f"Light mode window background luminance {light_data['win_bg_lum']:.4f} is not > 0.70"
        )
    if light_data["indigo_count"] < 100:
        errors.append(
            f"Light mode selected tab lacks indigo background ({light_data['indigo_count']} px)"
        )
    if light_data["white_count"] < 10:
        errors.append(
            f"Light mode selected tab lacks white text/icon ({light_data['white_count']} px)"
        )

    # Card contrast assertions
    if abs(dark_data["card_lum"] - dark_data["win_bg_lum"]) < 0.02:
        errors.append("Dark mode cards do not have visible contrast against window background")
    if abs(light_data["card_lum"] - light_data["win_bg_lum"]) < 0.01:
        errors.append("Light mode cards do not have visible contrast against window background")

    if errors:
        print("FAILURES:")
        for err in errors:
            print(f"  - {err}")
        return 1

    print("SUCCESS: All pixel proof assertions passed!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
