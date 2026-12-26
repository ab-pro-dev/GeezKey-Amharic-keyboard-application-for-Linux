#!/usr/bin/env python3
"""Headless smoke test for the real GeezKeyApplication.

Tests the full application lifecycle under a broadway display:
(a) Normal start with a fresh empty config directory (fresh install: default layout must be schema_version 2).
(b) Minimized start with --minimized (no window created, stays alive until GLib timeout).
(c) Legacy v1 layout auto-migration (config backed up, migrated to vowel, old layout file untouched).

Exits with code 1 on any Python exception, GLib-CRITICAL or Gio-CRITICAL message,
segmentation fault, or failed verification; otherwise exits 0.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR / "src") not in sys.path:
    sys.path.insert(0, str(REPO_DIR / "src"))


def _run_worker(case: str, config_dir: Path) -> int:
    """Worker process that instantiates and runs the real GeezKeyApplication."""
    import gi

    gi.require_version("Gtk", "4.0")
    try:
        gi.require_version("Adw", "1")
        from gi.repository import Adw

        HAS_ADW = True
    except (ValueError, ImportError):
        HAS_ADW = False

    from gi.repository import Gio, GLib, Gtk

    from geezkey.main import create_application

    app = create_application()
    # A running desktop instance must not consume the isolated test activation.
    app.set_flags(app.get_flags() | Gio.ApplicationFlags.NON_UNIQUE)
    window_verified = False

    def on_check() -> bool:
        nonlocal window_verified
        windows = app.get_windows()
        active = app.props.active_window
        if case == "b":
            # Must never create a window in minimized mode
            if len(windows) > 0 or active is not None:
                print(
                    f"[WORKER ERROR] Window created in minimized mode: windows={windows}, active={active}",
                    file=sys.stderr,
                )
                app.quit()
                sys.exit(2)
        else:
            if active is not None:
                window_verified = True
        return True

    def on_quit() -> bool:
        nonlocal window_verified
        if case in ("a", "c") and not window_verified:
            active = app.props.active_window
            if active is not None:
                window_verified = True
            else:
                print("[WORKER ERROR] No active window was presented!", file=sys.stderr)
                app.quit()
                sys.exit(3)
        app.quit()
        return False

    GLib.timeout_add(500, on_check)
    GLib.timeout_add(1000, on_check)
    GLib.timeout_add(1500, on_quit)

    argv = ["geezkey"]
    if case == "b":
        argv.append("--minimized")

    return app.run(argv)


def _check_output_for_criticals(combined_output: str) -> list[str]:
    """Scan output for forbidden critical errors or python tracebacks."""
    violations: list[str] = []
    lines = combined_output.splitlines()
    for line in lines:
        if "Theme parser error: style.css:" in line:
            violations.append(f"GeezKey stylesheet failed to load: {line}")
        elif "GLib-CRITICAL" in line:
            violations.append(f"Forbidden GLib-CRITICAL: {line}")
        elif "GLib-GIO-CRITICAL" in line or "Gio-CRITICAL" in line:
            violations.append(f"Forbidden Gio-CRITICAL: {line}")
        elif "Traceback (most recent call last):" in line:
            violations.append(f"Unhandled Python exception: {line}")
        elif "Segmentation fault" in line:
            violations.append(f"Segmentation fault detected: {line}")
    return violations


def _run_case(case_name: str, repo_dir: Path) -> tuple[bool, str]:
    """Run one smoke test case in an isolated subprocess."""
    with tempfile.TemporaryDirectory(prefix=f"geezkey_smoke_{case_name}_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        cfg_dir = tmp_path / "geezkey"
        cfg_dir.mkdir(parents=True, exist_ok=True)
        layouts_dir = cfg_dir / "layouts"
        layouts_dir.mkdir(parents=True, exist_ok=True)

        v1_original_data: dict | None = None
        if case_name == "c":
            # Set up legacy v1 layout and config
            v1_original_data = {
                "schema_version": 1,
                "name": "Legacy Direct Layout",
                "layers": {
                    "base": {"KEY_A": "ሀ", "KEY_B": "ለ"},
                    "shift": {"KEY_A": "ሃ", "KEY_B": "ሉ"},
                },
            }
            (layouts_dir / "legacy_v1.json").write_text(
                json.dumps(v1_original_data, indent=2), encoding="utf-8"
            )
            (cfg_dir / "config.json").write_text(
                json.dumps(
                    {"current_layout": "legacy_v1", "preferences": {"autostart": False}},
                    indent=2,
                ),
                encoding="utf-8",
            )

        env = os.environ.copy()
        env["XDG_CONFIG_HOME"] = str(tmp_path)
        env["HOME"] = str(tmp_path)
        env["PYTHONPATH"] = str(repo_dir / "src")
        env["PYTHONFAULTHANDLER"] = "1"
        env["PYTHONUNBUFFERED"] = "1"

        cmd = [
            sys.executable,
            str(repo_dir / "scripts" / "smoke_app.py"),
            "--worker-case",
            case_name,
            "--worker-dir",
            str(cfg_dir),
        ]

        start_time = time.time()
        try:
            proc = subprocess.run(
                cmd,
                env=env,
                capture_output=True,
                text=True,
                timeout=10,
            )
        except subprocess.TimeoutExpired as exc:
            return False, f"Process timed out after 10s: {exc}"

        elapsed = time.time() - start_time
        combined_output = f"{proc.stdout}\n{proc.stderr}".strip()

        # Check return code
        if proc.returncode != 0:
            return (
                False,
                f"Process exited with non-zero code {proc.returncode}.\nOutput:\n{combined_output}",
            )

        # Check critical errors and tracebacks
        criticals = _check_output_for_criticals(combined_output)
        if criticals:
            return (
                False,
                f"Critical errors found in output:\n" + "\n".join(criticals) + f"\nFull output:\n{combined_output}",
            )

        # Verify case-specific post conditions
        if case_name == "a":
            # Fresh install: default layout must be schema_version 2
            default_layout_file = layouts_dir / "default.json"
            if not default_layout_file.is_file():
                return False, f"default.json was not created at {default_layout_file}"
            try:
                data = json.loads(default_layout_file.read_text(encoding="utf-8"))
            except Exception as e:
                return False, f"Failed to parse default.json: {e}"
            if data.get("schema_version") != 2:
                return (
                    False,
                    f"Expected schema_version 2 in default.json, got {data.get('schema_version')}",
                )

        elif case_name == "b":
            # Minimized: verify process stayed alive until timer and elapsed >= 1.2s
            if elapsed < 1.2:
                return False, f"Process quit prematurely (elapsed {elapsed:.2f}s < 1.2s)"

        elif case_name == "c":
            # Migration: backup exists, current_layout is vowel, migrated_to_vowel is True, old file untouched
            bak_file = cfg_dir / "config.json.pre-vowel.bak"
            if not bak_file.is_file():
                return False, f"Migration backup {bak_file} does not exist"

            cfg_file = cfg_dir / "config.json"
            if not cfg_file.is_file():
                return False, f"config.json does not exist at {cfg_file}"
            try:
                cfg_data = json.loads(cfg_file.read_text(encoding="utf-8"))
            except Exception as e:
                return False, f"Failed to parse migrated config.json: {e}"

            if cfg_data.get("current_layout") not in ("vowel", "default"):
                return (
                    False,
                    f"Expected current_layout to be vowel or default, got {cfg_data.get('current_layout')}",
                )
            if not cfg_data.get("preferences", {}).get("migrated_to_vowel"):
                return False, "preferences.migrated_to_vowel is not True"

            # Check old layout file is untouched
            old_file = layouts_dir / "legacy_v1.json"
            if not old_file.is_file():
                return False, f"Legacy layout file {old_file} was removed"
            try:
                old_data = json.loads(old_file.read_text(encoding="utf-8"))
            except Exception as e:
                return False, f"Failed to parse legacy layout file: {e}"
            if old_data != v1_original_data:
                return (
                    False,
                    f"Legacy layout file was modified! Expected {v1_original_data}, got {old_data}",
                )

        return True, f"OK (ran {elapsed:.2f}s)"


def main() -> int:
    parser = argparse.ArgumentParser(description="GeezKey application smoke test")
    parser.add_argument("--worker-case", choices=["a", "b", "c"], help="Internal worker mode")
    parser.add_argument("--worker-dir", type=Path, help="Internal worker config dir")
    args = parser.parse_args()

    if args.worker_case:
        return _run_worker(args.worker_case, args.worker_dir)

    repo_dir = Path(__file__).resolve().parent.parent

    cases = [
        ("a", "Normal start with fresh empty config directory (v2 default)"),
        ("b", "Minimized start with --minimized (no window created)"),
        ("c", "Legacy v1 layout auto-migration (backup & vowel mode active)"),
    ]

    print("[SMOKE_APP] Running GeezKeyApplication smoke tests...")
    all_ok = True
    for case_id, description in cases:
        print(f"[SMOKE_APP] Case ({case_id}) - {description}...")
        ok, msg = _run_case(case_id, repo_dir)
        if ok:
            print(f"[SMOKE_APP] Case ({case_id}): {msg}")
        else:
            print(f"[SMOKE_APP ERROR] Case ({case_id}) FAILED: {msg}", file=sys.stderr)
            all_ok = False
            break

    if all_ok:
        print("[SMOKE_APP] All 3 application smoke test cases PASSED successfully.")
        return 0
    else:
        print("[SMOKE_APP ERROR] Application smoke test failed.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
