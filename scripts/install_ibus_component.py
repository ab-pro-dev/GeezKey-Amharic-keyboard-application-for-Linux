"""Install the GeezKey component for an existing engine or stage it for packaging."""

import argparse
import os
from pathlib import Path
import shlex
import xml.etree.ElementTree as ET

TEMPLATE = Path(__file__).resolve().parents[1] / "packaging/ibus/geezkey.xml.in"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--user", action="store_true", help="Use ~/.local/bin and XDG user data")
    target.add_argument("--prefix", type=Path, help="Absolute installation prefix")
    parser.add_argument("--component-dir", type=Path, help="Override the final XML directory")
    parser.add_argument("--destdir", type=Path, help="Package staging root")
    args = parser.parse_args()

    prefix = Path.home() / ".local" if args.user else args.prefix
    data = prefix / "share"
    if args.user:
        xdg = Path(os.environ.get("XDG_DATA_HOME", ""))
        if xdg.is_absolute():
            data = xdg
    directory = args.component_dir or data / "ibus/component"
    if any(not p.is_absolute() or ".." in p.parts for p in (prefix, directory)):
        parser.error("Use absolute installation paths without '..'")
    engine = prefix / "bin/geezkey-engine"
    if args.destdir:
        directory = args.destdir / directory.relative_to("/")
    elif not engine.is_file() or not os.access(engine, os.X_OK):
        parser.error(f"Install the executable first: {engine}")

    tree = ET.parse(TEMPLATE)
    tree.find("exec").text = shlex.quote(str(engine))
    output = directory / "geezkey.xml"
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with output.open("xb") as stream:
            tree.write(stream, encoding="utf-8", xml_declaration=True)
    except OSError as exc:
        parser.error(str(exc))
    print(f"Installed {output} for {engine}")


if __name__ == "__main__":
    main()
