#!/usr/bin/env python3
"""Validate distribution packaging metadata without requiring package tools."""

from __future__ import annotations

import argparse
import re
from pathlib import Path
import subprocess
import sys
import tomllib
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]


def read_project_version() -> str:
    with (ROOT / "pyproject.toml").open("rb") as stream:
        return str(tomllib.load(stream)["project"]["version"])


def debian_version(version: str) -> str:
    match = re.fullmatch(r"(\d+\.\d+\.\d+)rc(\d+)", version)
    if match:
        return f"{match.group(1)}~rc{match.group(2)}"
    return version


def read_line_value(path: Path, pattern: str) -> str:
    regex = re.compile(pattern, re.MULTILINE)
    match = regex.search(path.read_text(encoding="utf-8"))
    if not match:
        raise ValueError(f"{path}: missing metadata matching {pattern!r}")
    return match.group(1)


def check_files() -> list[str]:
    required = [
        "packaging/debian/control",
        "packaging/debian/changelog",
        "packaging/debian/rules",
        "packaging/debian/geezkey.install",
        "packaging/fedora/geezkey.spec",
        "packaging/arch/PKGBUILD",
        "packaging/ibus/geezkey.xml.in",
        "packaging/ibus/geezkey.xml",
        "packaging/org.geezkey.GeezKey.desktop",
        "packaging/icons/geezkey.png",
        "packaging/icons/org.geezkey.GeezKey.png",
    ]
    for size in (16, 24, 32, 48, 64, 128, 256, 512):
        for name in ("geezkey", "org.geezkey.GeezKey"):
            required.append(f"packaging/icons/hicolor/{size}x{size}/apps/{name}.png")
    return [name for name in required if not (ROOT / name).is_file()]


def check_metadata() -> list[str]:
    errors: list[str] = []
    project_version = read_project_version()
    expected_debian = debian_version(project_version)

    spec = ROOT / "packaging/fedora/geezkey.spec"
    pkgbuild = ROOT / "packaging/arch/PKGBUILD"
    template = ROOT / "packaging/ibus/geezkey.xml.in"
    rendered = ROOT / "packaging/ibus/geezkey.xml"

    changelog = (ROOT / "packaging/debian/changelog").read_text(encoding="utf-8")
    if not changelog.startswith(f"geezkey ({expected_debian}-"):
        errors.append(f"Debian changelog must start with version {expected_debian}")
    deb = ROOT / "packaging/debian"
    for path, required in (
        (deb / "control", ("python3-gi", "gir1.2-gtk-4.0", "gir1.2-adw-1", "gir1.2-ibus-1.0")),
        (deb / "geezkey.install", ("packaging/ibus/geezkey.xml usr/share/ibus/component/",
                                   "packaging/org.geezkey.GeezKey.desktop usr/share/applications/")),
        (spec, ("python3-gobject", "python3-ibus", "gtk4", "libadwaita", "pyproject-rpm-macros")),
        (pkgbuild, ("'python-gobject'", "'gtk4'", "'libadwaita'", "'ibus'")),
    ):
        content = path.read_text(encoding="utf-8")
        for token in required:
            if token not in content:
                errors.append(f"{path.name} is missing {token}")
    scripts = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"].get("scripts", {})
    for command, entry in (("geezkey", "geezkey.launcher:main"),
                           ("geezkey-engine", "geezkey.ibus.engine:run")):
        if scripts.get(command) != entry:
            errors.append(f"{command} must point to {entry}")
    for recipe, share, bindir in ((spec, "%{_datadir}", "%{_bindir}"),
                                   (pkgbuild, "/usr/share", "/usr/bin")):
        content = recipe.read_text()
        for marker in (f"{share}/ibus/component/geezkey.xml",
                       f"{share}/applications/org.geezkey.GeezKey.desktop",
                       f"s|@BINDIR@|{bindir}|g"):
            if marker not in content:
                errors.append(f"{recipe.name} is missing {marker}")

    try:
        actual = read_line_value(spec, r"^Version:\s+(\S+)$")
        if actual != expected_debian:
            errors.append(f"Fedora version is {actual!r}; expected {expected_debian!r}")
    except ValueError as exc:
        errors.append(str(exc))

    try:
        actual = read_line_value(pkgbuild, r"^pkgver=(\S+)$")
        if actual != project_version:
            errors.append(f"Arch version is {actual!r}; expected {project_version!r}")
    except ValueError as exc:
        errors.append(str(exc))

    template_text = template.read_text(encoding="utf-8")
    if template_text.replace("@BINDIR@", "/usr/bin") != rendered.read_text(encoding="utf-8"):
        errors.append("Rendered IBus XML differs from the template for /usr/bin")
    if "@BINDIR@/geezkey-engine" not in template_text:
        errors.append("IBus template must use @BINDIR@/geezkey-engine")
    if "@REPO_ROOT@" in template_text:
        errors.append("IBus packaging template contains a repository path placeholder")

    try:
        root = ET.parse(rendered).getroot()
        version = root.findtext("version")
        executable = root.findtext("exec")
        if version != expected_debian:
            errors.append(f"Rendered IBus version is {version!r}; expected {expected_debian!r}")
        if executable != "/usr/bin/geezkey-engine":
            errors.append(f"Rendered IBus executable is {executable!r}; expected /usr/bin/geezkey-engine")
    except (ET.ParseError, OSError) as exc:
        errors.append(f"Cannot parse rendered IBus component: {exc}")

    desktop = (ROOT / "packaging/org.geezkey.GeezKey.desktop").read_text(encoding="utf-8")
    for required_line in (
        "Type=Application",
        "Name=GeezKey",
        "Exec=geezkey",
        "Icon=org.geezkey.GeezKey",
    ):
        if required_line not in desktop.splitlines():
            errors.append(f"Desktop entry is missing {required_line!r}")

    forbidden = ("/home/", "@REPO_ROOT@")
    for path in (spec, pkgbuild, template, rendered):
        text = path.read_text(encoding="utf-8")
        for marker in forbidden:
            if marker in text:
                errors.append(f"{path.relative_to(ROOT)} contains forbidden path marker {marker!r}")

    return errors


def check_arch_syntax() -> list[str]:
    pkgbuild = ROOT / "packaging/arch/PKGBUILD"
    result = subprocess.run(
        ["bash", "-n", str(pkgbuild)],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        detail = result.stderr.strip() or "unknown shell syntax error"
        return [f"Arch PKGBUILD failed bash -n: {detail}"]
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tag", help="Require a matching release tag, e.g. v1.2.0-rc4")
    args = parser.parse_args()

    errors = [f"missing required file: {name}" for name in check_files()]
    if args.tag is not None:
        expected = "v" + re.sub(r"rc(\d+)$", r"-rc\1", read_project_version())
        if args.tag != expected:
            errors.append(f"Expected release tag {expected}, got {args.tag}")
    if not errors:
        errors.extend(check_metadata())
        errors.extend(check_arch_syntax())

    if errors:
        print("Packaging validation failed:", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    print(f"Packaging validation passed for GeezKey {read_project_version()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
