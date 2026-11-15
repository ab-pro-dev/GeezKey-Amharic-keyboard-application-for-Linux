#!/usr/bin/env python3
"""Headless smoke test for GeezKey UI and letter picker dialogs.

Runs under broadway or xvfb display, mounts an isolated temporary config dir,
instantiates AssignmentsPage in schema_version 2 mode, selects KEY_X, and verifies
FamilyPickerDialog, SingleLetterPickerDialog, and DirectEntryPickerDialog can be
created and presented without raising AttributeError or aborting.
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from importlib import resources
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
try:
    gi.require_version("Adw", "1")
    from gi.repository import Adw

    HAS_ADW = True
except (ValueError, ImportError):
    HAS_ADW = False

from gi.repository import GLib, Gtk

from geezkey.app.assignments_page import AssignmentsPage
from geezkey.app.letter_picker_dialog import (
    DirectEntryPickerDialog,
    FamilyPickerDialog,
    SingleLetterPickerDialog,
)
from geezkey.core.config_manager import ConfigManager


def main() -> int:
    exit_code = 0

    with tempfile.TemporaryDirectory(prefix="geezkey_smoke_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        layouts_dir = tmp_path / "layouts"
        layouts_dir.mkdir(parents=True, exist_ok=True)

        data_ref = resources.files("geezkey.core.data").joinpath(
            "default_layout_v2.json"
        )
        with data_ref.open("r", encoding="utf-8") as f:
            v2_data = json.load(f)

        (layouts_dir / "default_v2.json").write_text(
            json.dumps(v2_data, indent=2), encoding="utf-8"
        )
        (tmp_path / "config.json").write_text(
            json.dumps({"current_layout": "default_v2", "preferences": {}}, indent=2),
            encoding="utf-8",
        )

        cfg_mgr = ConfigManager(config_dir=tmp_path)

        app_cls = Adw.Application if HAS_ADW else Gtk.Application
        app = app_cls(application_id="org.geezkey.SmokeUI")

        def on_activate(application: Gtk.Application) -> None:
            nonlocal exit_code
            try:
                print(
                    "[SMOKE] Initializing test window with AssignmentsPage (v2 layout)..."
                )
                win_cls = Adw.ApplicationWindow if HAS_ADW else Gtk.ApplicationWindow
                win = win_cls(application=app, title="Smoke Test Window")
                win.set_default_size(1071, 728)

                page = AssignmentsPage(
                    config_manager=cfg_mgr,
                    layout_key="default_v2",
                )
                win.set_child(page)
                win.present()
                print("[SMOKE] Window and AssignmentsPage presented successfully.")

                print("[SMOKE] Selecting key KEY_X (family)...")
                page._v2_on_key_clicked("KEY_X", "X")
                assert page._v2_selected_key == "KEY_X", "Expected KEY_X selected"

                # 1. FamilyPickerDialog
                print("[SMOKE] Testing FamilyPickerDialog creation and presentation...")
                fam_dlg = FamilyPickerDialog(
                    parent_window=win,
                    on_select=lambda forms: None,
                )
                assert fam_dlg is not None, "FamilyPickerDialog instantiation failed"
                assert (
                    fam_dlg.get_titlebar() is not None
                ), "Missing titlebar on FamilyPickerDialog"
                assert (
                    fam_dlg.get_child() is not None
                ), "Missing content child on FamilyPickerDialog"
                fam_dlg.present()
                print("[SMOKE] FamilyPickerDialog presented cleanly.")

                # 2. SingleLetterPickerDialog
                print(
                    "[SMOKE] Testing SingleLetterPickerDialog creation and presentation..."
                )
                entry = page.v2_session.get_entry("base", "KEY_X")
                forms = entry if isinstance(entry, list) else [""] * 7
                single_dlg = SingleLetterPickerDialog(
                    parent_window=win,
                    form_index=1,
                    current_family_forms=forms,
                    on_select=lambda ch: None,
                )
                assert (
                    single_dlg is not None
                ), "SingleLetterPickerDialog instantiation failed"
                assert (
                    single_dlg.get_titlebar() is not None
                ), "Missing titlebar on SingleLetterPickerDialog"
                assert (
                    single_dlg.get_child() is not None
                ), "Missing content child on SingleLetterPickerDialog"
                single_dlg.present()
                print("[SMOKE] SingleLetterPickerDialog presented cleanly.")

                # 3. DirectEntryPickerDialog
                print(
                    "[SMOKE] Testing DirectEntryPickerDialog creation and presentation..."
                )
                direct_dlg = DirectEntryPickerDialog(
                    parent_window=win,
                    current_char="፥",
                    on_select=lambda ch: None,
                )
                assert (
                    direct_dlg is not None
                ), "DirectEntryPickerDialog instantiation failed"
                assert (
                    direct_dlg.get_titlebar() is not None
                ), "Missing titlebar on DirectEntryPickerDialog"
                assert (
                    direct_dlg.get_child() is not None
                ), "Missing content child on DirectEntryPickerDialog"
                direct_dlg.present()
                print("[SMOKE] DirectEntryPickerDialog presented cleanly.")

                # Clean up dialogs and window
                fam_dlg.close()
                single_dlg.close()
                direct_dlg.close()
                win.close()
                print("[SMOKE] All dialogs closed cleanly. UI smoke test PASSED.")
            except Exception as e:
                print(
                    f"[SMOKE ERROR] Exception during UI smoke test: {type(e).__name__}: {e}",
                    file=sys.stderr,
                )
                import traceback

                traceback.print_exc()
                exit_code = 1
            finally:
                app.quit()

        app.connect("activate", on_activate)
        app.run([])

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
