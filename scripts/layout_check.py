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

from geezkey.app.window import GeezKeyWindow


PAGES = ["home", "layout", "assignments", "shortcuts", "preferences", "about"]
SIZES = [
    (360, 640),
    (600, 700),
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


def run_layout_check() -> int:
    results: list[dict[str, Any]] = []
    queue = [(w, h, p) for w, h in SIZES for p in PAGES]

    app_cls = Adw.Application if HAS_ADW else Gtk.Application
    app = app_cls(
        application_id="org.geezkey.LayoutCheck",
        flags=Gio.ApplicationFlags.NON_UNIQUE,
    )

    def on_activate(a: Gtk.Application) -> None:
        a.hold()

        def process_next() -> bool:
            if not queue:
                a.release()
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
                        # Allow a subpixel margin (0.5px) due to baseline rounding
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
                    if width in (360, 600):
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

                # 6. Capture offscreen snapshot
                snapshot_path = f"/tmp/geezkey-{page_name}-{width}.png"
                capture_snapshot(win, snapshot_path)

                passed = (
                    worst_overflow <= 0.5
                    and controls_ok
                    and switcher_bar_ok
                    and tab_labels_ok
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

    # Print clean table
    print("\n" + "=" * 80)
    print("GEEZKEY RESPONSIVE LAYOUT VERIFICATION (18 CASES)")
    print("=" * 80)
    print(f"{'Page':<16} {'Size':<12} {'Status':<8} {'Worst Overflow':<16} {'Details'}")
    print("-" * 80)
    for r in results:
        size_str = f"{r['width']}x{r['height']}"
        overflow_str = f"{r['worst_overflow']:.1f} px"
        print(f"{r['page']:<16} {size_str:<12} {r['status']:<8} {overflow_str:<16} {r['issues']}")
    print("=" * 80)

    pass_count = sum(1 for r in results if r["status"] == "PASS")
    fail_count = len(results) - pass_count
    print(f"Summary: {pass_count}/18 PASS, {fail_count}/18 FAIL\n")

    return 0 if (pass_count == len(results) and len(results) == 18) else 1


if __name__ == "__main__":
    sys.exit(run_layout_check())
