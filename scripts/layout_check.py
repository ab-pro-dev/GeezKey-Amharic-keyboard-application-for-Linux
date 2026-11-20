#!/usr/bin/env python3
"""Automated responsive layout check across widths and pages for GeezKey."""

from __future__ import annotations

import atexit
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any

# Ensure local source tree is prioritized
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

broadway_proc = None
if "WAYLAND_DISPLAY" not in os.environ and "DISPLAY" not in os.environ:
    try:
        broadway_proc = subprocess.Popen(
            ["gtk4-broadwayd", ":9"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        os.environ["GDK_BACKEND"] = "broadway"
        os.environ["BROADWAY_DISPLAY"] = ":9"
        time.sleep(0.5)
    except Exception as exc:
        print(f"Warning: could not start broadway: {exc}", file=sys.stderr)

if broadway_proc:
    atexit.register(lambda: broadway_proc.terminate() if broadway_proc else None)

import gi

gi.require_version("Gtk", "4.0")
try:
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    HAS_ADW = True
except (ValueError, ImportError):
    HAS_ADW = False

from gi.repository import Gio, GLib, Gtk

GLib.log_set_writer_func(lambda *_: GLib.LogWriterOutput.HANDLED, None)

from geezkey.app.preferences_page import apply_theme
from geezkey.app.window import GeezKeyWindow
from PIL import Image


PAGES = ["home", "layout", "assignments", "shortcuts", "preferences", "about"]
SIZES = [
    (360, 640),
    (700, 700),
    (1400, 900),
]


def capture_snapshot(win: Gtk.Window, output_path: str) -> bool:
    try:
        paintable = Gtk.WidgetPaintable.new(win)
        snapshot = Gtk.Snapshot()
        paintable.snapshot(snapshot, win.get_width(), win.get_height())
        node = snapshot.to_node()
        if not node:
            return False
        renderer = win.get_native().get_renderer()
        if not renderer:
            return False
        texture = renderer.render_texture(node, None)
        if not texture:
            return False
        return texture.save_to_png(output_path)
    except Exception as exc:
        print(f"Warning: snapshot failed for {output_path}: {exc}", file=sys.stderr)
        return False


def is_hidden_by_container(w: Gtk.Widget) -> bool:
    p = w.get_parent()
    while p:
        if HAS_ADW and isinstance(p, Adw.Squeezer):
            vis_c = getattr(p.props, "visible_child", None)
            if vis_c and not (w == vis_c or w.is_ancestor(vis_c)):
                return True
        if isinstance(p, (Gtk.Stack, Adw.ViewStack if HAS_ADW else Gtk.Stack)):
            vis_c = getattr(p.props, "visible_child", None)
            if vis_c and not (w == vis_c or w.is_ancestor(vis_c)):
                return True
        p = p.get_parent()
    return False


def check_bottom_bar_no_ellipsis(win: Gtk.Window) -> tuple[bool, str]:
    if not HAS_ADW or not hasattr(win, "switcher_bar"):
        return True, ""
    def find_ellipsized(w: Gtk.Widget) -> list[str]:
        bad = []
        if isinstance(w, Gtk.Label) and w.get_mapped():
            txt = w.get_text()
            if "..." in txt or "…" in txt:
                bad.append(txt)
            layout = w.get_layout()
            if layout and layout.is_ellipsized():
                bad.append(txt)
        c = w.get_first_child()
        while c:
            bad.extend(find_ellipsized(c))
            c = c.get_next_sibling()
        return bad
    bad_labels = find_ellipsized(win.switcher_bar)
    if bad_labels:
        return False, f"ellipsized bottom bar labels: {bad_labels}"
    return True, ""


def run_layout_check() -> int:
    # Load stylesheet for accurate rendering
    css_file = REPO_ROOT / "src" / "geezkey" / "app" / "style.css"
    if css_file.is_file():
        provider = Gtk.CssProvider()
        provider.load_from_path(str(css_file))
        from gi.repository import Gdk
        disp = Gdk.Display.get_default()
        if disp:
            Gtk.StyleContext.add_provider_for_display(
                disp, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER
            )

    results: list[dict[str, Any]] = []
    # 18 cases across pages and sizes
    queue = [(w, h, p) for w, h in SIZES for p in PAGES]
    # Extra check for 450 px bottom bar
    queue.append((450, 640, "assignments"))

    bottom_bar_checks: dict[int, bool] = {}
    pixel_samples: list[dict[str, Any]] = []

    app_cls = Adw.Application if HAS_ADW else Gtk.Application
    app = app_cls(
        application_id="org.geezkey.LayoutCheck",
        flags=Gio.ApplicationFlags.NON_UNIQUE,
    )

    def on_activate(a: Gtk.Application) -> None:
        a.hold()

        def do_pixel_sampling() -> None:
            # Test key state pixel colors in dark and light themes
            themes = ["dark", "light"]
            
            def process_theme(thm_idx: int) -> None:
                if thm_idx >= len(themes):
                    a.release()
                    return

                thm = themes[thm_idx]
                apply_theme(thm)
                win = GeezKeyWindow(application=a)
                win.set_default_size(700, 700)
                if hasattr(win, "stack"):
                    win.stack.set_visible_child_name("assignments")
                if thm == "dark":
                    win.remove_css_class("light")
                    win.add_css_class("dark")
                else:
                    win.remove_css_class("dark")
                    win.add_css_class("light")
                win.present()

                def sample_theme() -> bool:
                    path = f"/tmp/geezkey-pixel-{thm}.png"
                    ok = capture_snapshot(win, path)
                    if ok and hasattr(win, "assignments_page"):
                        p = win.assignments_page
                        btn_fixed, _, _ = p._key_button_map.get("KEY_A", (None, None, None))
                        btn_assigned, _, _ = p._key_button_map.get("KEY_B", (None, None, None))
                        btn_empty, _, _ = p._key_button_map.get("KEY_MINUS", (None, None, None))

                        if btn_fixed and btn_assigned and btn_empty:
                            im = Image.open(path).convert("RGB")
                            def sample(btn: Gtk.Widget) -> tuple[int, int, int]:
                                ok_b, b = btn.compute_bounds(win)
                                sx = int(b.get_x() + b.get_width() - 4)
                                sy = int(b.get_y() + 4)
                                return im.getpixel((sx, sy))

                            c_fixed = sample(btn_fixed)
                            c_assigned = sample(btn_assigned)
                            c_empty = sample(btn_empty)

                            distinct = (c_fixed != c_assigned) and (c_fixed != c_empty) and (c_assigned != c_empty)
                            pixel_samples.append({
                                "theme": thm.capitalize(),
                                "fixed": c_fixed,
                                "assigned": c_assigned,
                                "empty": c_empty,
                                "distinct": distinct,
                            })

                    win.destroy()
                    GLib.idle_add(lambda: process_theme(thm_idx + 1))
                    return False

                GLib.timeout_add(200, sample_theme)

            process_theme(0)

        def process_next() -> bool:
            if not queue:
                GLib.idle_add(do_pixel_sampling)
                return False

            width, height, page_name = queue.pop(0)
            win = GeezKeyWindow(application=a)
            win.unmaximize()
            win.set_default_size(width, height)

            # Switch to requested page
            if hasattr(win, "stack"):
                win.stack.set_visible_child_name(page_name)

            win.present()

            def verify_case() -> bool:
                actual_width = win.get_width()
                target_width = width if actual_width <= 0 else actual_width
                # 1. Identify exempt keyboard chart scrollers
                chart_scrollers = []
                for p in (
                    getattr(win, "layout_page", None),
                    getattr(win, "assignments_page", None),
                ):
                    if p and hasattr(p, "chart_scroller"):
                        chart_scrollers.append(p.chart_scroller)

                # 2. Check widget overflow
                worst_overflow = 0.0
                worst_widget_info = ""

                def check_widget_overflow(w: Gtk.Widget) -> None:
                    nonlocal worst_overflow, worst_widget_info
                    if not w.get_visible() or not w.get_mapped():
                        return
                    if is_hidden_by_container(w):
                        return

                    # Exclude children inside keyboard chart horizontal scrollers
                    for cs in chart_scrollers:
                        if cs and w != cs and w.is_ancestor(cs):
                            return

                    ok, bounds = w.compute_bounds(win)
                    if ok:
                        right = bounds.get_x() + bounds.get_width()
                        overflow = right - target_width
                        if overflow > 0.5:
                            if overflow > worst_overflow:
                                worst_overflow = overflow
                                c_name = type(w).__name__
                                worst_widget_info = f"{c_name} (x={bounds.get_x():.1f}, w={bounds.get_width():.1f}, right={right:.1f})"

                    c = w.get_first_child()
                    while c:
                        check_widget_overflow(c)
                        c = c.get_next_sibling()

                check_widget_overflow(win)

                # 3. Check window control buttons (close/min/max)
                def find_window_controls(w: Gtk.Widget) -> list[Gtk.Widget]:
                    found = []
                    if "WindowControls" in type(w).__name__:
                        found.append(w)
                    c = w.get_first_child()
                    while c:
                        found.extend(find_window_controls(c))
                        c = c.get_next_sibling()
                    return found

                controls_ok = True
                controls = find_window_controls(win)
                for wc in controls:
                    if wc.get_visible() and wc.get_mapped():
                        ok, b = wc.compute_bounds(win)
                        if ok:
                            if b.get_x() < -2.0 or (b.get_x() + b.get_width()) > (target_width + 2.0):
                                controls_ok = False

                # 4. Check switcher bar reveal
                switcher_bar_ok = True
                if HAS_ADW and hasattr(win, "switcher_bar"):
                    is_revealed = win.switcher_bar.get_reveal()
                    if width in (360, 450, 700):
                        if not is_revealed:
                            switcher_bar_ok = False
                    elif width == 1400:
                        if is_revealed:
                            switcher_bar_ok = False

                # 5. Check no tab label ellipsized at 1400
                tab_labels_ok = True
                if width == 1400 and HAS_ADW and hasattr(win, "switcher_title"):
                    def check_labels(w: Gtk.Widget) -> bool:
                        if is_hidden_by_container(w):
                            return True
                        if isinstance(w, Gtk.Label) and w.get_mapped():
                            txt = w.get_text()
                            if "..." in txt or "…" in txt:
                                return False
                            layout = w.get_layout()
                            if layout and layout.is_ellipsized():
                                return False
                        c = w.get_first_child()
                        while c:
                            if not check_labels(c):
                                return False
                            c = c.get_next_sibling()
                        return True

                    tab_labels_ok = check_labels(win.switcher_title)

                # 6. Bottom bar no ellipsis check at 360 and 450
                bottom_bar_no_ellipsis = True
                bbar_err = ""
                if width in (360, 450):
                    bottom_bar_no_ellipsis, bbar_err = check_bottom_bar_no_ellipsis(win)
                    bottom_bar_checks[width] = bottom_bar_no_ellipsis

                # 7. Capture offscreen snapshot
                snapshot_path = f"/tmp/geezkey-{page_name}-{width}.png"
                capture_snapshot(win, snapshot_path)

                passed = (
                    worst_overflow <= 0.5
                    and controls_ok
                    and switcher_bar_ok
                    and tab_labels_ok
                    and bottom_bar_no_ellipsis
                )

                status_str = "PASS" if passed else "FAIL"
                issues = []
                if worst_overflow > 0.5:
                    issues.append(f"overflow: {worst_overflow:.1f}px ({worst_widget_info})")
                if not controls_ok:
                    issues.append("window controls out of bounds")
                if not switcher_bar_ok:
                    issues.append("switcher bar state unexpected")
                if not tab_labels_ok:
                    issues.append("tab label ellipsized")
                if not bottom_bar_no_ellipsis:
                    issues.append(bbar_err)

                issue_str = "; ".join(issues) if issues else "none"

                results.append(
                    {
                        "page": page_name,
                        "width": width,
                        "height": height,
                        "status": status_str,
                        "worst_overflow": worst_overflow,
                        "issues": issue_str,
                        "snapshot": snapshot_path,
                    }
                )

                win.destroy()
                GLib.idle_add(process_next)
                return False

            GLib.timeout_add(150, verify_case)
            return False

        GLib.idle_add(process_next)

    app.connect("activate", on_activate)
    app.run([])

    # Separate standard 18 cases from extra check
    std_results = [r for r in results if not (r["width"] == 450 and r["page"] == "assignments")]

    # Print clean table
    print("\n" + "=" * 80)
    print("GEEZKEY RESPONSIVE LAYOUT VERIFICATION (18 CASES)")
    print("=" * 80)
    print(f"{'Page':<16} {'Size':<12} {'Status':<8} {'Worst Overflow':<16} {'Details'}")
    print("-" * 80)
    for r in std_results:
        size_str = f"{r['width']}x{r['height']}"
        overflow_str = f"{r['worst_overflow']:.1f} px"
        print(f"{r['page']:<16} {size_str:<12} {r['status']:<8} {overflow_str:<16} {r['issues']}")
    print("=" * 80)

    pass_count = sum(1 for r in std_results if r["status"] == "PASS")
    fail_count = len(std_results) - pass_count
    print(f"Summary: {pass_count}/18 PASS, {fail_count}/18 FAIL\n")

    # Bottom bar assertion summary
    print("=" * 80)
    print("BOTTOM BAR ELLIPSIS ASSERTIONS (360 px & 450 px)")
    print("=" * 80)
    for w in (360, 450):
        b_ok = bottom_bar_checks.get(w, False)
        st = "PASS" if b_ok else "FAIL"
        print(f"Width {w} px bottom bar no ellipsis: {st}")
    print("=" * 80 + "\n")

    # Pixel proof summary
    print("=" * 80)
    print("KEY ASSIGNMENTS KEY STATE PIXEL SAMPLES (DARK & LIGHT THEMES)")
    print("=" * 80)
    print(f"{'Theme':<10} {'Key State':<16} {'Evdev Key':<12} {'Sampled RGB':<20} {'Status'}")
    print("-" * 80)
    for ps in pixel_samples:
        thm = ps["theme"]
        print(f"{thm:<10} {'key-fixed':<16} {'KEY_A':<12} {str(ps['fixed']):<20} {'PASS' if ps['distinct'] else 'FAIL'}")
        print(f"{thm:<10} {'key-assigned':<16} {'KEY_B':<12} {str(ps['assigned']):<20} {'PASS' if ps['distinct'] else 'FAIL'}")
        print(f"{thm:<10} {'key-empty':<16} {'KEY_MINUS':<12} {str(ps['empty']):<20} {'PASS' if ps['distinct'] else 'FAIL'}")
    print("=" * 80 + "\n")

    all_passed = (
        pass_count == len(std_results)
        and len(std_results) == 18
        and all(bottom_bar_checks.values())
        and all(ps["distinct"] for ps in pixel_samples)
    )
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(run_layout_check())
