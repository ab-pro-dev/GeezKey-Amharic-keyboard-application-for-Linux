# GeezKey — Customizable Amharic keyboard for Linux

GeezKey is a free, open-source Amharic keyboard for Linux powered by IBus. Type `selam` to write **ሰላም**, remap individual keys and customize Ge’ez vowel combinations. The desktop keyboard works offline after installation.

[Try GeezKey in your browser](https://geezkey.vercel.app/#try) · [GeezKey website](https://geezkey.vercel.app/) · [Install GeezKey](#quick-install)

Packages are available for Ubuntu, Debian, Kali Linux, Fedora, Arch Linux and CachyOS.

## Features

- **IBus Input Engine**: System-wide input method (`geezkey`) integrating with the desktop's standard input source selector.
- **Natural Vowel & Consonant Sequences**: Intuitive Amharic typing combining consonant keys (including digraphs/trigraphs such as `ch` → ቸ and `ts` → ፀ, plus a configurable break key `'`) with customizable 1–3 key vowel sequences (default: `e`, `u`, `i`, `a`, `ee`, `o`) and customizable standalone vowel-family tables (`አ` on plain vowel keys, `ዐ` on Shift vowel keys) within a configurable wait time.
- **Natural typing** — Type `bua` for ቧ, `lua` for ሏ and `Tua` for ጧ. Add alternative spellings under **Key Assignments → Typing rules**.
- **Key Assignments Editor**: Visual keyboard layout editor for Normal and Shift layers with seven standard forms and an optional eighth form, letter picker with search by sound, Vowel keys sequence editor, Consonant sequences editor, sticky bottom Save bar (`Ctrl+S`), and duplicate-family warnings.
- **Desktop Application**: Responsive GTK 4 / Libadwaita interface (360 px to 1400+ px) with system light/dark theme tracking, Home Quick guide and Try it box, layout creation/import/export/delete, compose wait time number box, and startup configuration.
- **Privacy & Security First**: Direct local composition, no network access, zero keystroke logging by default (debug logging strictly optional and off by default), the engine log file is readable only by the user (mode 0600), and the log directory is created private (mode 0700) when the engine creates it.

## Customize your typing

GeezKey 1.4.0 adds custom spellings and editable eighth forms. The old Ctrl+Shift letter shortcuts now pass through to your applications.

1. Open **Key Assignments** and select a key on the Normal or Shift layer. Click one form to change just that character. Browse letters, numerals and punctuation or paste a single character.
2. Under **Typing rules**, click **Add rule**. Enter `bwa` and choose ቧ. Check the preview and add the rule. Use **+** beside a rule to give the same character another spelling.
3. Press **Ctrl+S**. Focus a text field and try `bwa` and `bua`. Both now produce ቧ. Delete a rule and save to restore the previous behavior.

Each spelling uses 1–8 case-sensitive letters, digits or symbols from a US keyboard. Space ends a combination. The configured break key separates syllables. Each rule produces one character. Application shortcuts such as `Ctrl+Shift+C` pass through. GeezKey preserves legacy letter shortcuts in layout files but no longer activates them.

GeezKey tries the longest spelling at the start of a syllable. A custom rule wins a tie with a built-in spelling. For instance, changing `b` leaves `ba` intact. If you add `hh` and `hha`, pause after `hh` to get the shorter result. The editor blocks duplicate spellings and warns when one rule starts with another. Rules are saved per layout and included in exports. Keep a copy of your original layout if you need to open it in an older GeezKey version.

### Typing with `ua`

Type `bua` → ቧ, `lua` → ሏ, `mua` → ሟ, or `kua` → ኳ. For a Shift family, hold Shift for the consonant only, then type `ua`. For example, `Tua` gives ጧ. To keep the syllables separate, use the default apostrophe break key (`bu'a` → ቡኣ) or wait for ቡ to commit before typing `a`.

In **Key Assignments**, select a consonant and click the eighth tile to change its `ua` character. A plus sign means you can add one. Pick a letter or paste a character, then save with **Ctrl+S**.

The extra form works when `u` and `a` select forms 2 and 4. An existing vowel sequence starting with `ua` takes priority. The editor keeps any saved eighth form even while it is inactive.

## Quick Install

Follow the [one-time repository setup](https://ab-pro-dev.github.io/geezkey-apt/)
for your distribution. Use `sudo apt install geezkey` on Ubuntu, Debian or Kali,
`sudo dnf install geezkey` on Fedora, or `sudo pacman -Syu geezkey` on Arch
and CachyOS. The pacman command includes a full system upgrade.

### Installing downloaded files

For [1.4.0](docs/release-notes-1.4.0.md), choose the package for your distribution from [Releases](https://github.com/ab-pro-dev/GeezKey-Amharic-keyboard-application-for-Linux/releases). In the download folder, run the matching command.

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

GeezKey requires IBus. The 1.2.0 engine passed isolated X11 tests for
Amharic typing, Backspace and input switching. Desktop integration varies.
See the [compatibility notes](docs/installation.md#tested-environments) and
[report problems](https://github.com/ab-pro-dev/geezkey-apt/issues).

If GeezKey is missing from your input sources, run `geezkey --diagnose` in
your desktop session and follow the [activation steps](docs/installation.md#enabling-the-engine).

## Known Limitations

- **IBus only**: GeezKey requires the IBus input method framework (Fcitx5 is not supported).
- **On-screen keyboard** is unavailable.
- **Autostart file persistence**: Removing the package removes system binaries but leaves user files intact, including `~/.config/geezkey/`, `~/.cache/geezkey/`, and `~/.config/autostart/geezkey.desktop` (which must be deleted manually if autostart was enabled).
- **Input source switching** — Use your desktop’s input menu or switching shortcut (often `Super+Space`). **Preferences → Switching between English and Amharic** links to your keyboard settings when available.
- **Layer support** — The Normal and Shift layers handle typing. GeezKey passes Ctrl, Alt and Super combinations through to your applications after committing any pending syllable.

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
