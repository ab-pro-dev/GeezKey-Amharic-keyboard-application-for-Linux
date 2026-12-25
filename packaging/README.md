# Distribution packaging

GeezKey's runtime engine is implemented in Python and integrates with Linux
through IBus. Distribution packages install the same two console entry points:

- `geezkey` — GTK 4 / Libadwaita configuration application
- `geezkey-engine` — IBus engine launched by `ibus-daemon`

Available packaging definitions:

- `debian/` — Debian, Ubuntu, and Debian derivatives
- `fedora/geezkey.spec` — Fedora RPM builds
- `arch/PKGBUILD` — Arch Linux and Arch-based builds

All package definitions render `packaging/ibus/geezkey.xml.in` with the system
binary directory. This keeps the IBus component registration independent of the
repository path used during development.

Run the packaging validation command from the repository root:

```bash
python3 scripts/check_packaging.py
```

It checks package files, version consistency, IBus XML, desktop metadata,
referenced assets, repository-path leakage, and Arch shell syntax. It does not
replace building the package on its target distribution.

After installation, run `geezkey --diagnose` before reporting a portability
problem. This command is dependency-light and is designed to run even when the
GTK application dependencies are incomplete.

The Fedora and Arch definitions are packaging support, not runtime certification.
Each distribution and desktop environment still needs a smoke test covering IBus
registration, input-source activation, X11/Wayland key handling, and typing in a
real application.

## Linux CI

GitHub Actions runs independent Ubuntu, Debian, Kali, Fedora and Arch jobs
on pushes, pull requests and manual dispatch. Each job builds and installs
the native package inside a disposable container, checks installed imports
and IBus registry data, then runs logic tests and GTK tests under Xvfb.
The GTK job requires a working display. A live desktop session is still
needed to verify input switching and typing.

To reproduce one job locally from the repository root, run

```bash
docker run --rm --volume "$PWD:/source:ro" fedora:44 bash /source/scripts/ci_linux.sh
```
