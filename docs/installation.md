# Installation & Setup Guide

This guide covers installing, configuring, upgrading, launching, and uninstalling GeezKey on Linux.

## Requirements

- **Linux Operating System** (tested on Ubuntu 26.04.1 LTS)
- **IBus Daemon** (`ibus`)
- **Python 3.11+** (system Python 3; tested with Python 3.14.4)
- **GTK 4 and Libadwaita** (`gir1.2-gtk-4.0`, `gir1.2-adw-1`, `python3-gi`)

All dependencies are automatically resolved when installing via the Debian package.

## Installing the Debian Package

Download the `.deb` package (e.g., `geezkey_1.2.0~rc1-1_all.deb`) and install it using `apt`:

```bash
sudo apt install ./geezkey_1.2.0~rc1-1_all.deb
```

This installs:
- `/usr/bin/geezkey` — The GTK 4 / Libadwaita configuration application
- `/usr/bin/geezkey-engine` — The IBus engine launcher
- `/usr/share/applications/org.geezkey.GeezKey.desktop` — Desktop menu launcher
- `/usr/share/ibus/component/geezkey.xml` — System IBus component registration
- `/usr/lib/python3/dist-packages/geezkey/` — Python application package, core engine, and bundled default vowel layout

## Fedora and Arch packaging

GeezKey also includes native package definitions for Fedora and Arch Linux:

- Fedora: `packaging/fedora/geezkey.spec`
- Arch and Arch-based distributions: `packaging/arch/PKGBUILD`

These definitions install the same console entry points, desktop launcher, icons,
and IBus component as the Debian package. They are intended to be built from a
release source archive and still require IBus to be enabled in the user's desktop
session.

Fedora packages use `python3-gobject`, `python3-ibus`, `gtk4`, `libadwaita`, and
`ibus`. Arch packages use `python-gobject`, `gtk4`, `libadwaita`, and `ibus`.
Package names are distribution-specific; do not copy the Debian dependency names
to another distribution.

## Upgrading from Older Versions (such as 1.0.0-rc1)

To upgrade an existing installation:

1. Install the newer package directly over the old version:
   ```bash
   sudo apt install ./geezkey_1.2.0~rc1-1_all.deb
   ```
2. Restart IBus to ensure the running daemon loads the updated engine:
   ```bash
   ibus restart
   ```
3. **One-Time Automatic Migration**:
   When the GeezKey application starts for the first time after upgrading from 1.0.0-rc1:
   - The application detects that the active layout is an older v1 layout.
   - It creates a safety backup of your configuration at `~/.config/geezkey/config.json.pre-vowel.bak`.
   - It installs the bundled v2 layout as `~/.config/geezkey/layouts/vowel.json` (without overwriting if one already exists).
   - It switches the active layout to `vowel` and marks migration as complete in preferences.
   - **Your existing v1 layout files remain completely untouched on disk.**
   - The engine automatically translates legacy v1 layout files in memory, so custom legacy files remain readable if needed, although the graphical editor exclusively manages modern v2 vowel layouts.

## Registering a manual installation

Native packages already install the component XML. For a manual installation,
run the matching command from the source checkout after installing
`geezkey-engine`. The helper checks the executable and refuses to overwrite
an existing XML file.

| Engine location | Command |
| --- | --- |
| `~/.local/bin/geezkey-engine` | `python3 scripts/install_ibus_component.py --user` |
| `/usr/local/bin/geezkey-engine` | `sudo python3 scripts/install_ibus_component.py --prefix /usr/local` |
| `/usr/bin/geezkey-engine` | `sudo python3 scripts/install_ibus_component.py --prefix /usr` |

The XML goes under `share/ibus/component` in the selected prefix. User installs
respect `XDG_DATA_HOME`. Use `--component-dir /absolute/directory` for a custom
destination. Packagers can add `--destdir /absolute/staging/root` to stage the
XML with the final executable path.

GeezKey checks conventional user and XDG data directories for the file.
IBus may only scan its system directory by default. If the file is found but
the engine is missing, set `IBUS_COMPONENT_PATH` in the desktop session
environment **before IBus starts**. It replaces the search list, so retain
the existing directories. For example, for a user install on a system using
`/usr/share/ibus/component`, use

```sh
export IBUS_COMPONENT_PATH="${XDG_DATA_HOME:-$HOME/.local/share}/ibus/component:${IBUS_COMPONENT_PATH:-/usr/share/ibus/component}"
```

For a local prefix, substitute `/usr/local/share/ibus/component` for the
first directory. Avoid duplicate GeezKey registrations. Log out and back in
after changing the session environment. Setting the variable in a terminal
alone does not update an already running desktop daemon.

## Enabling the Engine

After installing or upgrading the package, ensure the IBus daemon recognizes the component:

1. **Restart the IBus daemon**:
   ```bash
   ibus restart
   ```
   *(Alternatively, log out of your desktop session and log back in.)*

2. **Verify component registration**:
   Check that `geezkey` is visible to IBus:
   ```bash
   ibus list-engine | grep geezkey
   ```
   You should see `geezkey - GeezKey (Amharic)`.
   Run `geezkey --diagnose` to compare the XML location with live registration.

3. **Add GeezKey in Desktop Settings**:
   - In GNOME: Open **Settings** > **Keyboard**.
   - Under **Input Sources**, click **Add...** (`+`).
   - Click the three vertical dots (`⋮`) or search for **Amharic**.
   - Select **GeezKey (Amharic)** and click **Add**.
   *(Note: Menu names and navigation steps may vary slightly depending on your GNOME version.)*

## Launching GeezKey

You can launch the configuration app in several ways:
- **Application Menu**: Search for "GeezKey" in your desktop application launcher.
- **Terminal**: Run `geezkey`.
- **Start Minimized**: Run `geezkey --minimized` (or `-m`) to start GeezKey in the background without opening the window.
- **Install Vowel Layout via CLI**: Run `geezkey --install-vowel-layout` as an advanced option that adds the bundled vowel layout as "vowel" without opening a window.
- **Diagnose an installation**: Run `geezkey --diagnose` to inspect the distribution, desktop session, display server, GTK/Libadwaita/IBus bindings, IBus component, and engine registration.

## Configuring Autostart

GeezKey can automatically start in the background when you log in:
1. Open GeezKey and navigate to the **Preferences** page.
2. Under **Startup**, toggle **Launch on Login** to ON.

This creates a user-level autostart entry at `~/.config/autostart/geezkey.desktop` with the `--minimized` flag.

## Uninstalling GeezKey

To remove the package from your system:

```bash
sudo apt remove geezkey
```

### Complete Cleanup

Package removal cleanly uninstalls system binaries and component XML files, but preserves user configurations and caches in accordance with Debian policy.

To remove all remaining user data and autostart files:
```bash
# Remove user configuration, backups, and custom layouts
rm -rf ~/.config/geezkey

# Remove engine logs
rm -rf ~/.cache/geezkey

# Remove login autostart entry (if enabled)
rm -f ~/.config/autostart/geezkey.desktop
```

## Tested Environments

GeezKey has been tested and verified in the following environment:
- **Operating System**: Ubuntu 26.04.1 LTS (Resolute Raccoon)
- **Display Server / Session Type**: Wayland
- **Desktop Environment**: GNOME (ubuntu:GNOME)
- **Python Version**: 3.14.4
- **Verified Operations**: Package installation (`.deb`), upgrade over an older package (such as 1.0.0-rc1), package removal, engine registration in IBus, input source switching, text typing in a GTK text editor, a web browser field, and a terminal emulator, background autostart, layout switching, and automated test suite.

### Cross-distribution verification

Checks on 2026-12-25 used GeezKey 1.2.0rc3. The Ubuntu desktop results
above come from earlier release testing.

| Target | Evidence from this checkout | Remaining checks |
| --- | --- | --- |
| Ubuntu 26.04.1 | Built and extracted the Debian package. IBus read the component into a temporary registry. The packaged engine composed `selam` as ሰላም and loaded a customized layout and the restored default. | Repeat live input switching and typing with the new build. |
| Kali 2026.2 amd64, XFCE/X11 | APT simulated installation from an empty package state using only the installer’s main package index and the local GeezKey package, with recommendations disabled. The solution included XFCE 4.20.4, Xorg, IBus 1.5.34, GTK 4.22.4, Libadwaita 1.9.0, Python 3.13.9 and Noto fonts. | Install the package and test a logged-in XFCE session. |
| CachyOS desktop 260809, KDE Plasma | The live image contains Python and PyGObject. Its package database lacks GTK 4, Libadwaita and IBus. | Install dependencies and the Arch package on an installed system, then test Plasma. |
| Fedora GNOME and KDE, Arch Linux | CI jobs are defined. No target build or desktop results are available yet. | Verify the native packages and run the desktop checks below. |

### Desktop checks for each target

1. Use a fresh test account. Record the package version, distribution, desktop
   and session type from the package manager and `geezkey --diagnose`.
2. Follow the activation steps above. On XFCE with IBus configured, open
   `ibus-setup` and add GeezKey under Input Method. Check `ibus engine`
   after switching to GeezKey and again after switching back.
3. In an editor, browser field and unsubmitted terminal line, type `selam`
   followed by a space. Expect ሰላም followed by a space. Press `h` then
   Backspace before the timeout and confirm no character reappears.
4. Duplicate the default layout, assign the ለ family to H, save, activate
   the copy and refocus the editor. Confirm `he` gives ለ. Switch back to
   the default and verify `he` gives ሀ. Reopen GeezKey to check persistence.
5. Record each result separately, including the application and any failed
   step. Verify package removal in the disposable test environment.

### Untested Environments

The following environments have **not** been tested:
- X11 display server sessions
- Other Linux distributions (Debian, Linux Mint, Kali Linux, Fedora, etc.)
- Other desktop environments (KDE Plasma, XFCE, MATE, Cinnamon, etc.)
- Electron-based desktop applications
- Applications without preedit support

Native Fedora and Arch package definitions are now present, but runtime typing
has not yet been verified on those distributions. Kali Linux remains a target for
the next compatibility test, especially XFCE/X11.

## Known Limitations

- **IBus only**: Requires the IBus input method framework.
- **On-Screen Keyboard**: The "On-Screen Keyboard" switch in Preferences is currently a preview setting that only stores a configuration value; no virtual on-screen keyboard is implemented yet.
- **Autostart file persistence**: Removing the package (`sudo apt remove geezkey`) removes system binaries but leaves user files intact, including `~/.config/geezkey/`, `~/.cache/geezkey/`, and `~/.config/autostart/geezkey.desktop` (which must be deleted manually if autostart was enabled).
- **Input source switching**: Switching between English and Amharic uses your desktop's input-source controls (e.g., `Super+Space` or the top-bar language indicator). GeezKey does not modify system input-switching shortcuts.
- **Layer support**: Only the `base` and `shift` layers are supported. Modifiers like `Ctrl`, `Alt`, and `Super` (Meta) immediately finish any pending letter and pass through to preserve desktop application shortcuts (except configured `Ctrl+Shift` / `Ctrl+Shift+Alt` letter shortcuts).
