# GeezKey 1.2.0-rc2 Release Notes

**GeezKey `1.2.0-rc2`** (`1.2.0~rc2-1` Debian package / `1.2.0rc2` Python package) adds X11/XWayland keycode calibration, dependency version pins, and cross-distro packaging fixes over `1.2.0-rc1`.

## What's New Since 1.2.0-rc1

- **X11 / XWayland & Wayland Keycode Calibration**: Automatically detects whether IBus sends raw Wayland evdev keycodes or X11 (`evdev+8`) keycodes, including proper `BackSpace` / `Escape` handling and `IBus.keyval_name` fallback only when the hardware keycode is unknown.
- **Hard Libadwaita Dependency & Startup Pinning**: Requires `Gdk 4.0` and exits cleanly with `"Please install libadwaita"` if `Adw` is missing, plus fixes an unguarded `Adw` reference in the Home page delete flow.
- **Explicit Dependency Version Pins**: `debian/control` and `pyproject.toml` now declare minimum versions (`python3 >= 3.11`, `gir1.2-gtk-4.0 >= 4.6`, `gir1.2-adw-1 >= 1.4`, `gir1.2-ibus-1.0 >= 1.5`).
- **Templated IBus Component Paths**: Replaced local developer paths in `src/geezkey/ibus/component.xml` and `run_engine.sh`, and templated `@BINDIR@/geezkey-engine` in `packaging/ibus/geezkey.xml.in` during Debian builds.
- **Preferences Cleanup**: Hid the unfinished "On-Screen Keyboard" switch in Preferences while keeping `enable_osk` stored in `config.json`.

## Install Command

Download `geezkey_1.2.0.rc2-1_all.deb` from GitHub Releases and install it with:

```bash
sudo apt install ./geezkey_1.2.0.rc2-1_all.deb
ibus restart
```

Then open **Settings > Keyboard > Input Sources**, add **Amharic → GeezKey (Amharic)**, and switch input sources using your desktop shortcut (e.g., `Super+Space`).

## Compatibility & Tested Environments

- **Tested**: Ubuntu (GNOME, Wayland, and apps running through XWayland).
- **Pending**: Kali XFCE (X11) test pending.
- **Expected to work**: Other Debian-based distros with Python 3.11+, GTK 4 (`>= 4.6`), Libadwaita (`>= 1.4`), and IBus 1.5 (for example Ubuntu 24.04 or newer).

## Known Limits

- **Older libraries**: Ubuntu 22.04, Debian 12, and Linux Mint 21 have older GTK/Libadwaita/Python versions than the current baseline.
- **IBus only**: GeezKey requires the IBus input method framework (Fcitx5 is not supported).
- **Other limits**: The "On-Screen Keyboard" switch is hidden until the virtual keyboard UI is implemented; only the Normal and Shift layers are customizable.
