"""Dependency-light console launcher for GeezKey."""

from __future__ import annotations

import sys
from typing import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv if argv is None else argv)
    if "--diagnose" in args:
        from geezkey.diagnostics import run_diagnostics

        return run_diagnostics(args)

    from geezkey.main import main as gui_main

    return gui_main(args)


if __name__ == "__main__":
    raise SystemExit(main())
