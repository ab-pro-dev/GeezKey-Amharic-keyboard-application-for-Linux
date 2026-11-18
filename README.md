# GeezKey

GeezKey is a customizable keyboard application and IBus input method engine for typing Amharic on Linux. It provides natural vowel-combination typing (consonant key followed by a vowel key within a configurable wait time), alongside a modern GTK 4 and Libadwaita desktop application to customize key assignments, create, import, export, and switch keyboard layouts.

## Features

- **IBus Input Engine**: System-wide input method (`geezkey`) integrating with the desktop's standard input source selector.
- **Natural Vowel Typing**: Intuitive Amharic typing combining consonant keys with vowel keys (`a`, `u`, `i`, `e`, `o`) within a configurable wait time. Includes standalone vowels, single-form tuning, and Ethiopic punctuation.
- **Key Assignments Editor**: Visual keyboard layout editor for base and shift layers with 7-form family buttons, letter picker with search by sound, direct character entry, and duplicate-family warnings.
- **Hot-Reloading**: Automatically picks up layout edits, wait time adjustments, and active layout switches when focusing any input field, without restarting the engine process.
- **Desktop Application**: GTK 4 / Libadwaita interface with live input mode detection, compose wait time number box, light/dark theme preference, and startup configuration.
- **Privacy & Security First**: Direct local composition, no network access, zero keystroke logging by default (debug logging strictly optional and off by default), the engine log file is readable only by the user (mode 0600), and the log directory is created private (mode 0700) when the engine creates it.

## Quick Install

Download the Debian package (`.deb`) from the releases page and install it using `apt`:

```bash
sudo apt install ./geezkey_1.1.0~rc1-1_all.deb
```

For detailed setup and upgrade instructions, see the [Installation Guide](docs/installation.md).

## Quick Start

1. **Activate the engine**: After installation, run `ibus restart` (or log out and back in).
2. **Add input source**: Open **Settings > Keyboard**, select **Add Input Source**, search for **Amharic**, and choose **GeezKey (Amharic)**.
3. **Switch and type**: Switch to GeezKey using your desktop's input switcher (e.g., `Super+Space`) and begin typing:
   - Type `h` then `a` to produce `ሀ`, `h` then `u` to produce `ሁ`, `h` then `i` to produce `ሂ`.
   - Type `h` then `a` then `a` (double `a`) to produce `ሃ`.
   - Type `h` then `e` to produce `ሄ`, `h` alone (or wait for timeout) to produce `ህ`, and `h` then `o` to produce `ሆ`.
   - To type the word "salaam" (`ሰላም`), type `s` + `a` (`ሰ`), `l` + `a` + `a` (`ላ`), and `m` alone (`ም`).
4. **Manage layouts & preferences**: Open the **GeezKey** application from your application menu or terminal (`geezkey`) to customize key assignments, adjust wait time, or import layouts.

## Tested Environments

GeezKey has been tested and verified in the following environment:
- **Operating System**: Ubuntu 26.04.1 LTS (Resolute Raccoon)
- **Session Type**: Wayland
- **Desktop Environment**: GNOME (ubuntu:GNOME)
- **Python Version**: 3.14.4
- **Verification**: Package installation (`.deb`), upgrade over an older package (such as 1.0.0-rc1), package removal, engine registration in IBus, input source switching, text typing in a GTK text editor, a web browser field, and a terminal emulator, background autostart, layout switching, and automated test suite.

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

## Documentation

- [Installation Guide](docs/installation.md) — Detailed installation, engine activation, upgrading, autostart, and uninstallation instructions.
- [User Guide](docs/user-guide.md) — Vowel typing rules, walkthrough of all application pages, key editor, layout management, and troubleshooting.
- [Layout Schema Specification](docs/layout-schema.md) — Specification for layout schema version 2 (families, direct entries, vowel tables).
- [Architecture & Security](docs/architecture.md) — Internal design, compose engine state machine, IBus engine timer, hot-reload, and privacy guarantees.
- [Vowel Mode Design Record](docs/vowel-mode-design.md) — Architecture and design specification record for the vowel-combination typing engine.

## License

This project is licensed under the [MIT License](LICENSE).
