"""Static guard tests verifying no deprecated or invalid GTK 4 / Libadwaita API calls
and no invalid super().do_* virtual method chain-ups exist in GeezKey code."""

from pathlib import Path
import re

FORBIDDEN_PATTERNS = [
    ".set_show_title_buttons(",
    ".get_show_title_buttons(",
    "Gtk.Dialog.run(",
    ".set_has_frame(",
    ".pack_start(",
    ".pack_end(",
]

SUPER_DO_PATTERN = re.compile(r"super\(\)\.do_")


def scan_text_for_violations(content: str, filename: str = "<string>") -> list[str]:
    violations: list[str] = []
    lines = content.splitlines()
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        for pat in FORBIDDEN_PATTERNS:
            if pat in line:
                violations.append(
                    f"{filename}:{lineno}: forbidden call '{pat}' found in: {stripped}"
                )
    return violations


def scan_text_for_super_do_violations(content: str, filename: str = "<string>") -> list[str]:
    violations: list[str] = []
    lines = content.splitlines()
    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        if SUPER_DO_PATTERN.search(line):
            violations.append(
                f"{filename}:{lineno}: forbidden super().do_* call found in: {stripped}"
            )
    return violations


def test_no_forbidden_ui_api_calls_in_app() -> None:
    app_dir = Path(__file__).resolve().parent.parent / "src" / "geezkey" / "app"
    assert app_dir.is_dir(), f"Expected app directory at {app_dir}"

    all_violations: list[str] = []
    py_files = sorted(app_dir.glob("*.py"))
    assert len(py_files) > 0, "No python files found in app directory"

    for py_file in py_files:
        content = py_file.read_text(encoding="utf-8")
        all_violations.extend(scan_text_for_violations(content, py_file.name))

    assert not all_violations, (
        f"Found {len(all_violations)} forbidden UI API calls:\n"
        + "\n".join(all_violations)
    )


def test_no_super_do_calls_in_entire_codebase() -> None:
    src_dir = Path(__file__).resolve().parent.parent / "src" / "geezkey"
    assert src_dir.is_dir(), f"Expected src directory at {src_dir}"

    all_violations: list[str] = []
    py_files = sorted(src_dir.rglob("*.py"))
    assert len(py_files) > 0, "No python files found in src/geezkey"

    for py_file in py_files:
        content = py_file.read_text(encoding="utf-8")
        all_violations.extend(scan_text_for_super_do_violations(content, str(py_file)))

    assert not all_violations, (
        f"Found {len(all_violations)} forbidden super().do_* calls:\n"
        + "\n".join(all_violations)
    )


def test_guard_catches_synthetic_violations() -> None:
    for pat in FORBIDDEN_PATTERNS:
        dummy_code = f"def foo(obj):\n    obj{pat}True)\n"
        violations = scan_text_for_violations(dummy_code, "dummy.py")
        assert len(violations) == 1, f"Guard failed to catch {pat}"
        assert pat in violations[0]


def test_super_do_guard_catches_synthetic_violations() -> None:
    bad_snippets = [
        "def do_startup(self):\n    super().do_startup()\n",
        "def do_activate(self):\n    super().do_activate()\n",
        "def do_shutdown(self):\n    super().do_shutdown()\n",
    ]
    for snippet in bad_snippets:
        violations = scan_text_for_super_do_violations(snippet, "dummy.py")
        assert len(violations) == 1, f"Failed to catch violation in:\n{snippet}"
        assert "super().do_" in violations[0]

    # Verify that valid idioms are NOT flagged:
    valid_snippets = [
        "IBus.Engine.do_focus_in(self)",
        "Adw.Application.do_startup(self)",
        "Gtk.Application.do_startup(self)",
        "super().__init__(**kwargs)",
        "self.do_something()",
    ]
    for snippet in valid_snippets:
        violations = scan_text_for_super_do_violations(snippet, "valid.py")
        assert len(violations) == 0, f"Valid idiom incorrectly flagged:\n{snippet}"
