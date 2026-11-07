# GeezKey

GeezKey is a customizable keyboard application and IBus input method engine for typing Amharic on Linux. It provides direct key-to-character mapping for base and shift layers, alongside a modern GTK 4 and Libadwaita desktop application to create, edit, import, export, and switch keyboard layouts.

## Features

- **IBus Input Engine**: System-wide input method (`geezkey`) integrating with the desktop's standard input source selector.
- **Customizable Layouts**: Visual keyboard layout editor supporting base and shift layers with real-time character assignment and JSON import/export.
- **Hot-Reloading**: Automatically picks up layout edits and active layout switches when focusing any input field, without restarting the engine process.
- **Desktop Application**: GTK 4 / Libadwaita interface with live input mode detection, light/dark theme preference, and startup configuration.
- **Privacy & Security First**: Direct local mapping, no network access, no background keylogging by default (debug logging strictly optional and off by default), and restricted file permissions (0600 logs, 0700 cache directory).

## Quick Install

Download the Debian package (`.deb`) from the releases page and install it using `apt`:

```bash
sudo apt install ./geezkey_1.0.0~rc1-1_all.deb
```

For detailed setup instructions, see the [Installation Guide](docs/installation.md).

## Quick Start

1. **Activate the engine**: After installation, run `ibus restart` (or log out and back in).
2. **Add input source**: Open **Settings > Keyboard**, select **Add Input Source**, search for **Amharic**, and choose **GeezKey (Amharic)**.
3. **Switch and type**: Switch to GeezKey using your desktop's input switcher (e.g., `Super+Space`) and begin typing.
4. **Manage layouts**: Open the **GeezKey** application from your application menu or terminal (`geezkey`) to view or customize layouts.

## Tested Environments

GeezKey 1.0.0~rc1 has been tested and verified in the following environment:
- **Operating System**: Ubuntu 26.04.1 LTS (Resolute Raccoon)
- **Session Type**: Wayland
- **Desktop Environment**: GNOME (ubuntu:GNOME)
- **Python Version**: 3.14.4
- **Verification**: Package build (`.deb`), system installation, engine registration in IBus, input source switching, text typing in GTK text editors, background autostart, layout switching, and automated test suite (261 tests).

### Untested Environments

The following environments have **not** yet been tested:
- X11 display server sessions
- Other Linux distributions (Debian, Linux Mint, Fedora, Arch Linux, Kali Linux, etc.)
- Other desktop environments (KDE Plasma, XFCE, MATE, Cinnamon, etc.)
- Web browsers (Firefox, Chrome, Chromium)
- Terminal emulators (GNOME Terminal, Alacritty, Kitty)
- Electron-based desktop applications (VS Code, Slack, Discord)

## Known Limitations

- **Direct mapping only**: Version 1.0 implements direct key-to-character mapping only. There is no phonetic transliteration or vowel-combination input mode (e.g., typing 'h' followed by 'e' to produce 'ሀ'); phonetic input is planned for a future release.
- **No predictive text**: There is no predictive text, autocomplete, or dictionary lookup; text is entered character by character.
- **No layout deletion in GUI**: The application does not currently have a "Delete Layout" button. To remove a layout, delete its JSON file manually from `~/.config/geezkey/layouts/`.
- **No custom application icon**: The application does not yet bundle custom icon artwork and uses generic system/settings icons.
- **Autostart file persistence**: Removing the package (`sudo apt remove geezkey`) removes system binaries but leaves user files intact, including `~/.config/geezkey/`, `~/.cache/geezkey/`, and `~/.config/autostart/geezkey.desktop` (which must be deleted manually if autostart was enabled).
- **Shortcuts page**: The Shortcuts page configures GNOME's desktop-wide input switching shortcut (`org.gnome.desktop.wm.keybindings switch-input-source`). It does not register an application-specific direct hotkey and has no effect on non-GNOME desktop environments.
- **On-Screen Keyboard**: The "On-Screen Keyboard" switch in Preferences is currently a preview setting that stores a boolean configuration value; no virtual on-screen keyboard is implemented yet.
- **Layer support**: Only the `base` and `shift` layers are supported. Modifiers like `Ctrl`, `Alt`, and `Super` (Meta) immediately pass through to preserve desktop application shortcuts.

## Documentation

- [Installation Guide](docs/installation.md) — Detailed installation, engine activation, autostart, and uninstallation instructions.
- [User Guide](docs/user-guide.md) — Walkthrough of all application pages, layout management, JSON schema, and troubleshooting.
- [Architecture & Security](docs/architecture.md) — Internal design, component data flow, GTK-free testable core, hot-reload mechanism, and security/privacy guarantees.

## License

This project is licensed under the [MIT License](LICENSE).
