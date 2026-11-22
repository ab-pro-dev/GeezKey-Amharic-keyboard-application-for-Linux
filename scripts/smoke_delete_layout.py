#!/usr/bin/env python3
"""Smoke test for GeezKey layout creation, deletion, and active layout protection."""

from __future__ import annotations

from pathlib import Path
import shutil
import sys

# Ensure local source tree is prioritized
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "src"))

from geezkey.core.config_manager import ConfigManager
from geezkey.core.layout_manager import (
    create_layout,
    delete_layout,
    get_active_layout,
)


def run_smoke_test() -> int:
    smoke_dir = Path.home() / ".cache" / "geezkey_smoke_test"
    if smoke_dir.exists():
        shutil.rmtree(smoke_dir)
    smoke_dir.mkdir(parents=True, exist_ok=True)

    try:
        cm = ConfigManager(smoke_dir)
        cm.ensure_initialized()

        # Create layouts "a" and "b"
        res_a = create_layout(cm, "a", copy_from="default")
        if not res_a.ok:
            print(f"Error creating layout 'a': {res_a.message}", file=sys.stderr)
            return 1

        res_b = create_layout(cm, "b", copy_from="default")
        if not res_b.ok:
            print(f"Error creating layout 'b': {res_b.message}", file=sys.stderr)
            return 1

        # Print layout list before deleting "b"
        layouts_before = sorted(cm.list_layouts())
        print(f"Layout list before deleting 'b': {layouts_before}")

        # Delete "b"
        del_res = delete_layout(cm, "b")
        if not del_res.ok:
            print(f"Error deleting layout 'b': {del_res.message}", file=sys.stderr)
            return 1

        # Print layout list after deleting "b"
        layouts_after = sorted(cm.list_layouts())
        print(f"Layout list after deleting 'b': {layouts_after}")

        # Try to delete the active layout
        active_name = get_active_layout(cm)
        refused_res = delete_layout(cm, active_name)
        print(f"Attempting to delete active layout '{active_name}':")
        print(f"Refusal text: {refused_res.message}")

        if refused_res.ok:
            print("Error: delete_layout unexpectedly succeeded on active layout!", file=sys.stderr)
            return 1

        return 0
    finally:
        if smoke_dir.exists():
            shutil.rmtree(smoke_dir)


if __name__ == "__main__":
    sys.exit(run_smoke_test())
