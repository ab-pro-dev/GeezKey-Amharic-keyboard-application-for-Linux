# GeezKey

GeezKey is a customizable keyboard application and IBus input method engine for typing Amharic on Linux. It provides natural vowel-combination typing (consonant key followed by a vowel key within a configurable wait time), alongside a modern GTK 4 and Libadwaita desktop application to customize key assignments, create, import, export, and switch keyboard layouts.

## Features

- **IBus Input Engine**: System-wide input method (`geezkey`) integrating with the desktop's standard input source selector.
- **Natural Vowel & Consonant Sequences**: Intuitive Amharic typing combining consonant keys (including digraphs/trigraphs such as `ch` → ቸ and `ts` → ፀ, plus a configurable break key `'`) with customizable 1–3 key vowel sequences (default: `e`, `u`, `i`, `a`, `ee`, `o`) and customizable standalone vowel-family tables (`አ` on plain vowel keys, `ዐ` on Shift vowel keys) within a configurable wait time.
- **Customizable Labialized Letter Shortcuts**: Type 25 labialized characters (`ኋ`, `ሏ`, `ሟ`, `ጓ`, etc.) with `Ctrl+Shift+<key>` (or `Ctrl+Shift+Alt+<key>`) and customize them on the Shortcuts page.
- **Key Assignments Editor**: Visual keyboard layout editor for Normal and Shift layers with 7-form family tiles, letter picker with search by sound, Vowel keys sequence editor, Consonant sequences editor, sticky bottom Save bar (`Ctrl+S`), and duplicate-family warnings.
- **Desktop Application**: Responsive GTK 4 / Libadwaita interface (360 px to 1400+ px) with system light/dark theme tracking, Home Quick guide and Try it box, layout creation/import/export/delete, compose wait time number box, and startup configuration.
- **Privacy & Security First**: Direct local composition, no network access, zero keystroke logging by default (debug logging strictly optional and off by default), the engine log file is readable only by the user (mode 0600), and the log directory is created private (mode 0700) when the engine creates it.

## Quick Install

On Ubuntu, Debian and Kali, follow the [one-time signed APT repository setup](https://github.com/ab-pro-dev/geezkey-apt#one-time-setup).
Then run `sudo apt install geezkey`. Future versions published to this repository
are available through APT updates.

### Installing downloaded files

For [1.2.0-rc4](docs/release-notes-1.2.0-rc4.md), choose the package for your distribution from [Releases](https://github.com/ab-pro-dev/GeezKey-Amharic-keyboard-application-for-Linux/releases). In the download folder, run the matching command.

| Distribution | Install command |
| --- | --- |
| Ubuntu, Debian, Kali | `sudo apt install ./geezkey.deb` |
| Fedora | `sudo dnf install ./geezkey.rpm` |
| Arch Linux | `sudo pacman -U ./geezkey.pkg.tar.zst` |

For older releases, use the actual filename you downloaded.

For detailed setup and upgrade instructions, see the [Installation Guide](docs/installation.md).

## Quick Start

1. **Activate the engine**: After installation, run `ibus restart` (or log out and back in).
2. On GNOME, add **GeezKey (Amharic)** under **Settings > Keyboard > Input Sources**. On desktops using standalone IBus, run `ibus-setup` and add it under **Input Method**.
3. **Switch and type**: Switch to GeezKey using your desktop's input switcher (e.g., `Super+Space`) and begin typing:
   - Type `h` then `e` to produce `ሀ`, `h` then `u` to produce `ሁ`, `h` then `i` to produce `ሂ`.
   - Type `h` then `a` to produce `ሃ`.
   - Type `h` then `e` then `e` (double `e`) to produce `ሄ`, `h` alone (or wait for timeout) to produce `ህ`, and `h` then `o` to produce `ሆ`.
   - To type the word "selam" (`ሰላም`), type `s` + `e` (`ሰ`), `l` + `a` (`ላ`), and `m` alone (`ም`).
   - With no consonant pending, plain vowel keys type the `አ` family (`e`=`አ`, `u`=`ኡ`, `i`=`ኢ`, `a`=`ኣ`, `ee`=`ኤ`, `aa`=`እ`, `o`=`ኦ`), and Shift+vowel keys type the `ዐ` family (`Shift+e`=`ዐ`, `Shift+u`=`ዑ`, `Shift+i`=`ዒ`, `Shift+a`=`ዓ`, `Shift+e Shift+e`=`ዔ`, `Shift+a Shift+a`=`ዕ`, `Shift+o`=`ዖ`). Both tables are customizable under **Key Assignments > Vowel keys** (**Change family...** / **Add table**).
4. **Manage layouts & preferences**: Open the **GeezKey** application from your application menu or terminal (`geezkey`) to customize key assignments, adjust wait time, or import layouts.

## Linux compatibility

GeezKey requires IBus. Earlier desktop testing covered Ubuntu with GNOME on
Wayland. The [cross-distribution test run](https://github.com/ab-pro-dev/GeezKey-Amharic-keyboard-application-for-Linux/actions/runs/51844604063)
passed package and automated tests on Ubuntu, Debian, Kali, Fedora and Arch
before the RC4 version change. Live typing with RC4 still needs verification.

If GeezKey is missing from your input sources, run `geezkey --diagnose` in
your desktop session and follow the [activation steps](docs/installation.md#enabling-the-engine).

## Known Limitations

- **IBus only**: GeezKey requires the IBus input method framework (Fcitx5 is not supported).
- **On-screen keyboard** is unavailable.
- **Autostart file persistence**: Removing the package removes system binaries but leaves user files intact, including `~/.config/geezkey/`, `~/.cache/geezkey/`, and `~/.config/autostart/geezkey.desktop` (which must be deleted manually if autostart was enabled).
- **Input source switching**: Switching between English and Amharic uses your desktop's input-source controls (for example `Super+Space` or the top-bar language indicator on GNOME/Ubuntu). The Shortcuts page links to your system keyboard settings and manages GeezKey's customizable letter shortcuts (`Ctrl+Shift+<key>` / `Ctrl+Shift+Alt+<key>`).
- **Layer support**: Only the `base` and `shift` layers are supported. Modifiers like `Ctrl`, `Alt`, and `Super` (Meta) immediately finish any pending letter and pass through to preserve desktop application shortcuts.

## Documentation

- [Installation Guide](docs/installation.md) — Detailed installation, engine activation, upgrading, autostart, and uninstallation instructions.
- [User Guide](docs/user-guide.md) — Vowel typing rules, walkthrough of all application pages, key editor, layout management, and troubleshooting.
- [Layout Schema Specification](docs/layout-schema.md) — Specification for layout schema version 2 (families, direct entries, vowel tables).
- [Architecture & Security](docs/architecture.md) — Internal design, compose engine state machine, IBus engine timer, hot-reload, and privacy guarantees.
- [Vowel Mode Design Record](docs/vowel-mode-design.md) — Architecture and design specification record for the vowel-combination typing engine.

## Running tests

With the application dependencies and pytest installed, run `python3 -m pytest -q`.
When GTK cannot open a display, pytest skips the widget tests marked
`@pytest.mark.gtk`. Add that marker to new tests that construct GTK widgets.
Use `-rs` to see skip reasons.

To run the two groups independently from the repository root, use

```bash
python3 -m pytest -q -m 'not gtk'
bash scripts/with_gtk_display.sh python3 -m pytest -q -m gtk
```

Run `scripts/run_smoke_ui.sh` for the dialog and application smoke tests.
The display helper checks the current session, then tries Xvfb with xauth
or GTK 4 Broadway. It exits with an error if it cannot open a display.

## License

This project is licensed under the [MIT License](LICENSE).
