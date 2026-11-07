# Installation & Setup Guide

This guide covers installing, configuring, launching, and uninstalling GeezKey on Linux.

## Requirements

- **Linux Operating System** (tested on Ubuntu 26.04.1 LTS)
- **IBus Daemon** (`ibus`)
- **Python 3.11+** (system Python 3)
- **GTK 4 and Libadwaita** (`gir1.2-gtk-4.0`, `gir1.2-adw-1`, `python3-gi`)

All dependencies are automatically resolved when installing via the Debian package.

## Installing the Debian Package

Download the `.deb` package (e.g., `geezkey_1.0.0~rc1-1_all.deb`) and install it using `apt`:

```bash
sudo apt install ./geezkey_1.0.0~rc1-1_all.deb
```

This installs:
- `/usr/bin/geezkey` — The GTK 4 / Libadwaita configuration application
- `/usr/bin/geezkey-engine` — The IBus engine launcher
- `/usr/share/applications/geezkey.desktop` — Desktop menu launcher
- `/usr/share/ibus/component/geezkey.xml` — System IBus component registration
- `/usr/lib/python3/dist-packages/geezkey/` — Python application package and default layout

## Enabling the Engine

After installing the package, the IBus daemon must recognize the newly installed component:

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

You can launch the configuration app in two ways:
- **Application Menu**: Search for "GeezKey" in your desktop application launcher.
- **Terminal**: Run `geezkey`.

To start GeezKey in the background without opening the window:
```bash
geezkey --minimized
```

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

Package removal cleanly uninstalls system binaries and components, but preserves user configurations and caches in accordance with Debian policy.

To remove all remaining user data and autostart files:
```bash
# Remove user configuration and custom layouts
rm -rf ~/.config/geezkey

# Remove engine logs
rm -rf ~/.cache/geezkey

# Remove login autostart entry (if enabled)
rm -f ~/.config/autostart/geezkey.desktop
```

## Tested Environments

GeezKey 1.0.0~rc1 has been tested and verified in the following environment:
- **Distribution**: Ubuntu 26.04.1 LTS (Resolute Raccoon)
- **Display Server / Session Type**: Wayland
- **Desktop Environment**: GNOME (ubuntu:GNOME)
- **Python Version**: 3.14.4
- **Verified Operations**: `.deb` package installation, engine discovery via `ibus restart`, input source addition in GNOME settings, typing into GTK text editors, background autostart, layout editing and switching, and uninstallation.

### Untested Environments

The following environments have **not** yet been tested:
- X11 display server sessions
- Other Linux distributions (Debian, Linux Mint, Kali Linux, Fedora, Arch Linux)
- Other desktop environments (KDE Plasma, XFCE, MATE, Cinnamon)
- Web browsers (Firefox, Chrome, Chromium)
- Terminal emulators (GNOME Terminal, Alacritty, Kitty)
- Electron-based applications (VS Code, Slack, Discord)

## Known Limitations

- **Direct mapping only**: Version 1.0 implements direct key-to-character mapping only. There is no phonetic transliteration or vowel-combination typing; phonetic input is planned for a future release.
- **No predictive text**: No predictive text or word suggestions are implemented.
- **No GUI layout deletion**: Layouts cannot be deleted from within the GUI. Custom layouts must be deleted manually from `~/.config/geezkey/layouts/`.
- **No custom application icon**: Uses generic system icons.
- **Autostart file remains**: The autostart desktop file `~/.config/autostart/geezkey.desktop` is managed in user space and remains after running `apt remove`; it must be deleted manually if autostart was enabled.
- **Shortcuts page**: Configures the GNOME desktop input switching shortcut (`org.gnome.desktop.wm.keybindings switch-input-source`). It does not register an application-specific hotkey and does not affect non-GNOME environments.
- **On-Screen Keyboard**: The On-Screen Keyboard toggle in Preferences is a configuration preview only; no virtual keyboard exists in version 1.0.
- **Modifiers**: Only `base` and `shift` layers are supported. Shortcuts using `Ctrl`, `Alt`, or `Super` pass through directly to the underlying application.
