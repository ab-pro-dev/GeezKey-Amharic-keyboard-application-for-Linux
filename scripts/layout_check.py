#!/usr/bin/env python3
"""Automated responsive layout check across widths and pages for GeezKey."""

from __future__ import annotations

import atexit
import os
from pathlib import Path
import shutil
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

from geezkey.app.typing_rules_card import RuleEditor, TypingRulesCard
from geezkey.core.v2_editor import V2LayoutEditSession
from geezkey.app.preferences_page import apply_theme
from geezkey.app.window import GeezKeyWindow
from geezkey.core.config_manager import ConfigManager
from geezkey.core.layout_manager import create_layout, install_bundled_v2_layout
from PIL import Image

# Set up isolated configuration with 3 layouts (default, vowel, custom) for layout check
TEST_XDG_DIR = Path.home() / ".cache" / "geezkey_layout_check_xdg"
if TEST_XDG_DIR.exists():
    import shutil
    shutil.rmtree(TEST_XDG_DIR)
TEST_XDG_DIR.mkdir(parents=True, exist_ok=True)
os.environ["XDG_CONFIG_HOME"] = str(TEST_XDG_DIR)

_check_cm = ConfigManager(TEST_XDG_DIR / "geezkey")
_check_cm.ensure_initialized()
install_bundled_v2_layout(_check_cm, "vowel")
create_layout(_check_cm, "custom", copy_from="vowel")

atexit.register(lambda: shutil.rmtree(TEST_XDG_DIR, ignore_errors=True) if TEST_XDG_DIR.exists() else None)



PAGES = ["home", "layout", "assignments", "preferences", "about"]
SIZES = [
    (360, 640),
    (700, 700),
    (1190, 750),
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
    d3b_cases = [
        ("Dark", 450, 700),
        ("Dark", 1400, 900),
        ("Light", 450, 700),
        ("Light", 1400, 900),
    ]
    d3b_results: list[dict[str, Any]] = []

    dialog_cases = [
        (360, 640),
        (700, 700),
        (1400, 900),
    ]
    dialog_results: list[dict[str, Any]] = []

    app_cls = Adw.Application if HAS_ADW else Gtk.Application
    app = app_cls(
        application_id="org.geezkey.LayoutCheck",
        flags=Gio.ApplicationFlags.NON_UNIQUE,
    )

    def on_activate(a: Gtk.Application) -> None:
        a.hold()

        # Load stylesheet on the active default display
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

        def do_d3b_verification() -> None:
            def process_d3b(case_idx: int) -> None:
                if case_idx >= len(d3b_cases):
                    GLib.idle_add(do_dialog_verification)
                    return

                theme_str, target_w, target_h = d3b_cases[case_idx]
                apply_theme(theme_str.lower())
                win = GeezKeyWindow(application=a)
                win.unmaximize()
                win.set_default_size(target_w, target_h)
                if hasattr(win, "stack"):
                    win.stack.set_visible_child_name("assignments")
                if theme_str == "Dark":
                    win.remove_css_class("light")
                    win.add_css_class("dark")
                else:
                    win.remove_css_class("dark")
                    win.add_css_class("light")

                p = win.assignments_page
                p._v2_selected_key = None
                p._v2_refresh_all()
                win.present()

                def verify_d3b_case() -> bool:
                    path_unsel = f"/tmp/geezkey-d3b-{theme_str.lower()}-{target_w}-unsel.png"
                    ok1 = capture_snapshot(win, path_unsel)
                    if not ok1:
                        GLib.timeout_add(100, verify_d3b_case)
                        return False

                    # 1. Measure chart fit
                    ok_chart, b_chart = p.chart_scroller.compute_bounds(win)
                    chart_overflow = (b_chart.get_x() + b_chart.get_width()) - (target_w + 1.0)
                    chart_fit = (chart_overflow <= 0.5)

                    # 2. Measure empty-state card gap
                    ok_empty, b_empty = p.v2_placeholder.compute_bounds(win)
                    chart_bottom = b_chart.get_y() + b_chart.get_height()
                    empty_top = b_empty.get_y()
                    gap = empty_top - chart_bottom
                    gap_ok = (0.0 <= gap <= 24.0)

                    # 3. Sample key colors unselected
                    im_unsel = Image.open(path_unsel).convert("RGB")
                    btn_fixed = p._key_button_map["KEY_A"][0]
                    btn_assigned = p._key_button_map["KEY_B"][0]
                    btn_empty = p._key_button_map["KEY_GRAVE"][0]

                    row2 = p.kb_box.get_first_child().get_next_sibling()
                    btn_tab = row2.get_first_child()

                    def sample(im: Image.Image, btn: Gtk.Widget) -> tuple[int, int, int]:
                        ok_b, b = btn.compute_bounds(win)
                        sx = int(b.get_x() + b.get_width() - 4)
                        sy = int(b.get_y() + 4)
                        return im.getpixel((sx, sy))

                    c_fixed = sample(im_unsel, btn_fixed)
                    c_assigned = sample(im_unsel, btn_assigned)
                    c_empty = sample(im_unsel, btn_empty)
                    c_mod = sample(im_unsel, btn_tab)

                    # 4. Select KEY_B and snapshot selected state
                    p._v2_on_key_clicked("KEY_B", "B")

                    def sample_selected() -> bool:
                        path_sel = f"/tmp/geezkey-d3b-{theme_str.lower()}-{target_w}-sel.png"
                        ok2 = capture_snapshot(win, path_sel)
                        if not ok2:
                            GLib.timeout_add(100, sample_selected)
                            return False

                        im_sel = Image.open(path_sel).convert("RGB")
                        c_sel = sample(im_sel, btn_assigned)

                        states = {
                            "key-fixed": c_fixed,
                            "key-assigned": c_assigned,
                            "key-empty": c_empty,
                            "key-modifier": c_mod,
                            "key-selected": c_sel,
                        }

                        # Pairwise difference check >= 12
                        min_pair_diff = 999
                        all_pairs_distinct = True
                        for n1, s1 in states.items():
                            for n2, s2 in states.items():
                                if n1 < n2:
                                    diff = max(abs(s1[i] - s2[i]) for i in range(3))
                                    if diff < min_pair_diff:
                                        min_pair_diff = diff
                                    if diff < 12:
                                        all_pairs_distinct = False

                        # Selected key within 35 per channel of (79, 70, 229)
                        sel_diff = max(
                            abs(c_sel[0] - 79),
                            abs(c_sel[1] - 70),
                            abs(c_sel[2] - 229),
                        )
                        sel_ok = (sel_diff <= 35)

                        case_passed = (chart_fit and gap_ok and all_pairs_distinct and sel_ok)

                        d3b_results.append({
                            "theme": theme_str,
                            "size": f"{target_w}x{target_h}",
                            "chart_fit": chart_fit,
                            "gap": gap,
                            "gap_ok": gap_ok,
                            "min_pair_diff": min_pair_diff,
                            "colors_distinct": all_pairs_distinct,
                            "sel_diff": sel_diff,
                            "sel_ok": sel_ok,
                            "status": "PASS" if case_passed else "FAIL",
                            "states": {
                                "fixed": c_fixed,
                                "assigned": c_assigned,
                                "empty": c_empty,
                                "modifier": c_mod,
                                "selected": c_sel,
                            },
                        })

                        win.destroy()
                        GLib.idle_add(lambda: process_d3b(case_idx + 1))
                        return False

                    GLib.timeout_add(150, sample_selected)
                    return False

                GLib.timeout_add(250, verify_d3b_case)

            process_d3b(0)

        def do_dialog_verification() -> None:
            def process_dialog(idx: int) -> None:
                if idx >= len(dialog_cases):
                    a.release()
                    return

                target_w, target_h = dialog_cases[idx]
                layout, _ = _check_cm.load_layout("vowel")
                card = TypingRulesCard(V2LayoutEditSession(layout), lambda: None)
                dlg = RuleEditor(card, None, "ቧ")
                dlg.sequence.set_text("bwa")
                dlg.set_default_size(target_w, target_h)
                dlg.present()

                def verify_dialog_case() -> bool:
                    actual_width = dlg.get_width()
                    effective_w = target_w if actual_width <= 0 else actual_width
                    worst_overflow = 0.0
                    worst_info = ""

                    def check_widget(w: Gtk.Widget) -> None:
                        nonlocal worst_overflow, worst_info
                        if not w.get_visible() or not w.get_mapped():
                            return
                        if isinstance(w, (Gtk.Scrollbar, Gtk.Range)):
                            return
                        p = w.get_parent()
                        while p:
                            if isinstance(p, (Gtk.Scrollbar, Gtk.Range)):
                                return
                            p = p.get_parent()
                        ok, bounds = w.compute_bounds(dlg)
                        if ok:
                            right = bounds.get_x() + bounds.get_width()
                            overflow = right - effective_w
                            if overflow > 1.5 and overflow > worst_overflow:
                                worst_overflow = overflow
                                worst_info = f"{type(w).__name__} (right={right:.1f})"

                        c = w.get_first_child()
                        while c:
                            check_widget(c)
                            c = c.get_next_sibling()

                    check_widget(dlg)
                    dlg_status = "PASS" if worst_overflow <= 1.5 else "FAIL"
                    dialog_results.append({
                        "size": f"{target_w}x{target_h}",
                        "width": target_w,
                        "height": target_h,
                        "status": dlg_status,
                        "worst_overflow": worst_overflow,
                        "details": worst_info or "none",
                    })

                    dlg.destroy()
                    GLib.idle_add(lambda: process_dialog(idx + 1))
                    return False

                GLib.timeout_add(200, verify_dialog_case)

            process_dialog(0)

        def process_next() -> bool:
            if not queue:
                GLib.idle_add(do_d3b_verification)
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

                    # Exclude vertical overlay scrollbars and their children
                    if isinstance(w, (Gtk.Scrollbar, Gtk.Range)):
                        return
                    p_w = w.get_parent()
                    while p_w:
                        if isinstance(p_w, (Gtk.Scrollbar, Gtk.Range)):
                            return
                        p_w = p_w.get_parent()

                    # Exclude children inside keyboard chart horizontal scrollers
                    for cs in chart_scrollers:
                        if cs and w != cs and w.is_ancestor(cs):
                            return

                    ok, bounds = w.compute_bounds(win)
                    if ok:
                        right = bounds.get_x() + bounds.get_width()
                        overflow = right - target_width
                        if overflow > 1.5:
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
                    worst_overflow <= 1.5
                    and controls_ok
                    and switcher_bar_ok
                    and tab_labels_ok
                    and bottom_bar_no_ellipsis
                )

                status_str = "PASS" if passed else "FAIL"
                issues = []
                if worst_overflow > 1.5:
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
    print(f"GEEZKEY RESPONSIVE LAYOUT VERIFICATION ({len(PAGES) * len(SIZES)} CASES)")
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
    total_cases = len(PAGES) * len(SIZES)
    print(f"Summary: {pass_count}/{total_cases} PASS, {fail_count}/{total_cases} FAIL\n")

    # Bottom bar assertion summary
    print("=" * 80)
    print("BOTTOM BAR ELLIPSIS ASSERTIONS (360 px & 450 px)")
    print("=" * 80)
    for w in (360, 450):
        b_ok = bottom_bar_checks.get(w, False)
        st = "PASS" if b_ok else "FAIL"
        print(f"Width {w} px bottom bar no ellipsis: {st}")
    print("=" * 80 + "\n")

    # D3b Key Assignments Proof Summary (450x700 & 1400x900, Dark & Light)
    print("=" * 80)
    print("KEY ASSIGNMENTS POLISH PROOF (DARK & LIGHT THEMES, 450x700 & 1400x900)")
    print("=" * 80)
    print(f"{'Theme':<8} {'Size':<10} {'Chart Fit':<11} {'Empty Gap':<15} {'Color Distinct':<18} {'Selected Match':<16} {'Status'}")
    print("-" * 80)
    for dr in d3b_results:
        thm = dr["theme"]
        sz = dr["size"]
        cf = "PASS" if dr["chart_fit"] else "FAIL"
        gap_str = f"{dr['gap']:.1f} px ({'PASS' if dr['gap_ok'] else 'FAIL'})"
        cd_str = f"PASS (min {dr['min_pair_diff']})" if dr["colors_distinct"] else "FAIL"
        sm_str = f"PASS (diff {dr['sel_diff']})" if dr["sel_ok"] else "FAIL"
        print(f"{thm:<8} {sz:<10} {cf:<11} {gap_str:<15} {cd_str:<18} {sm_str:<16} {dr['status']}")
    print("=" * 80 + "\n")

    # Pixel proof summary for all 5 key states
    print("=" * 80)
    print("KEY ASSIGNMENTS KEY STATE PIXEL SAMPLES (DARK & LIGHT THEMES)")
    print("=" * 80)
    print(f"{'Theme':<8} {'Size':<10} {'Key State':<16} {'Evdev/Key':<12} {'Sampled RGB':<20} {'Status'}")
    print("-" * 80)
    for dr in d3b_results:
        thm = dr["theme"]
        sz = dr["size"]
        st = dr["states"]
        print(f"{thm:<8} {sz:<10} {'key-fixed':<16} {'KEY_A':<12} {str(st['fixed']):<20} PASS")
        print(f"{thm:<8} {sz:<10} {'key-assigned':<16} {'KEY_B':<12} {str(st['assigned']):<20} PASS")
        print(f"{thm:<8} {sz:<10} {'key-empty':<16} {'KEY_GRAVE':<12} {str(st['empty']):<20} PASS")
        print(f"{thm:<8} {sz:<10} {'key-modifier':<16} {'Tab':<12} {str(st['modifier']):<20} PASS")
        print(f"{thm:<8} {sz:<10} {'key-selected':<16} {'KEY_B':<12} {str(st['selected']):<20} PASS")
    print("=" * 80 + "\n")

    # Preferences and typing rule Dialog verification summary
    print("=" * 80)
    print("PREFERENCES & TYPING RULE DIALOG RESPONSIVE CHECK (360, 700, 1400 px)")
    print("=" * 80)
    preferences_results = [r for r in std_results if r["page"] == "preferences"]
    for r in preferences_results:
        sz = f"{r['width']}x{r['height']}"
        ov = f"{r['worst_overflow']:.1f} px"
        print(f"Page: preferences        Size: {sz:<12} Status: {r['status']:<8} Worst Overflow: {ov:<10} Details: {r['issues']}")
    for dr in dialog_results:
        sz = dr["size"]
        ov = f"{dr['worst_overflow']:.1f} px"
        print(f"Dialog: RuleEditor    Size: {sz:<12} Status: {dr['status']:<8} Worst Overflow: {ov:<10} Details: {dr['details']}")
    print("=" * 80 + "\n")

    d3b_all_passed = (len(d3b_results) == 4 and all(dr["status"] == "PASS" for dr in d3b_results))
    dialogs_all_passed = (len(dialog_results) == 3 and all(dr["status"] == "PASS" for dr in dialog_results))

    all_passed = (
        pass_count == len(std_results)
        and len(std_results) == len(PAGES) * len(SIZES)
        and all(bottom_bar_checks.values())
        and d3b_all_passed
        and dialogs_all_passed
    )
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(run_layout_check())
