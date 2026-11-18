# Installation & Setup Guide

This guide covers installing, configuring, upgrading, launching, and uninstalling GeezKey on Linux.

## Requirements

- **Linux Operating System** (tested on Ubuntu 26.04.1 LTS)
- **IBus Daemon** (`ibus`)
- **Python 3.11+** (system Python 3; tested with Python 3.14.4)
- **GTK 4 and Libadwaita** (`gir1.2-gtk-4.0`, `gir1.2-adw-1`, `python3-gi`)

All dependencies are automatically resolved when installing via the Debian package.

## Installing the Debian Package

Download the `.deb` package (e.g., `geezkey_1.1.0~rc1-1_all.deb`) and install it using `apt`:

```bash
sudo apt install ./geezkey_1.1.0~rc1-1_all.deb
```

This installs:
- `/usr/bin/geezkey` — The GTK 4 / Libadwaita configuration application
- `/usr/bin/geezkey-engine` — The IBus engine launcher
- `/usr/share/applications/geezkey.desktop` — Desktop menu launcher
- `/usr/share/ibus/component/geezkey.xml` — System IBus component registration
- `/usr/lib/python3/dist-packages/geezkey/` — Python application package, core engine, and bundled default vowel layout

## Upgrading from Older Versions (such as 1.0.0-rc1)

To upgrade an existing installation:

1. Install the newer package directly over the old version:
   ```bash
   sudo apt install ./geezkey_1.1.0~rc1-1_all.deb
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

### Untested Environments

The following environments have **not** been tested:
- X11 display server sessions
- Other Linux distributions (Debian, Linux Mint, Kali Linux, Fedora, etc.)
- Other desktop environments (KDE Plasma, XFCE, MATE, Cinnamon, etc.)
- Electron-based desktop applications
- Applications without preedit support

## Known Limitations

- **Labialized letters**: Typing for the labialized "w" letters (for example ጓ ቋ ኳ ሏ ሟ ሷ ቧ) is not implemented yet (the layout file format already has room for the "w" series).
- **Fixed vowel keys**: The vowel keys (`A`, `U`, `I`, `E`, `O`) are fixed in this version and cannot be edited in the UI.
- **No application icon**: The application does not yet bundle custom icon artwork and uses generic system/settings icons.
- **On-Screen Keyboard**: The "On-Screen Keyboard" switch in Preferences is currently a preview setting that only stores a configuration value; no virtual on-screen keyboard is implemented yet.
- **Autostart file persistence**: Removing the package (`sudo apt remove geezkey`) removes system binaries but leaves user files intact, including `~/.config/geezkey/`, `~/.cache/geezkey/`, and `~/.config/autostart/geezkey.desktop` (which must be deleted manually if autostart was enabled).
- **Shortcuts page**: The Shortcuts page configures GNOME's desktop-wide input switching shortcut (`org.gnome.desktop.wm.keybindings switch-input-source`). It only works on GNOME and has no effect on other desktop environments.
- **No layout deletion in GUI**: The application does not currently have a "Delete Layout" button. To remove a layout, delete its JSON file manually from `~/.config/geezkey/layouts/`.
- **Layer support**: Only the `base` and `shift` layers are supported. Modifiers like `Ctrl`, `Alt`, and `Super` (Meta) immediately finish any pending letter and pass through to preserve desktop application shortcuts.
