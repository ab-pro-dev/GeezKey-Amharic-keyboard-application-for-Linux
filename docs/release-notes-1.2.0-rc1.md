# GeezKey 1.2.0-rc1 Release Notes

**GeezKey `1.2.0-rc1`** (`1.2.0~rc1-1` Debian package / `1.2.0rc1` Python package) brings a full GTK 4 / Libadwaita UI redesign and deep typing customization over `1.1.0-rc1`.

## What's New Since 1.1.0-rc1

- **Redesigned UI & Responsive Layout**: Modern indigo-accented GTK 4 / Libadwaita interface, automatic system light/dark theme tracking, responsive 360 px to 1400+ px layout with adaptive bottom navigation, and proper window/dock identity (`org.geezkey.GeezKey`).
- **Home Dashboard Improvements**: Live **Quick guide** showing key combinations from your active layout, a **Try it** scratchpad with live layout hint, and a **Delete** layout button (moves inactive custom layouts to the Trash).
- **Key Assignments Redesign & Always-Visible Save**: Interactive color-coded keyboard chart, sticky bottom **Save** bar (`Ctrl+S`), save toast notifications, Save/Discard/Cancel prompt on leaving or closing, and higher contrast on non-assignable keys.
- **Customizable Vowel Sequences**: Choose 1-to-3-key sequences for forms 1, 2, 3, 4, 5, and 7 (default: `e`, `u`, `i`, `a`, `ee`, `o` — e.g. `he` = `ሀ`, `ha` = `ሃ`, `hee` = `ሄ`, `selam` = `ሰላም`).
- **Consonant Sequences & Break Key**: Type multi-key consonant families such as `ch` → `ቸ` and `ts` → `ፀ`, and use the configurable break key (`'`) to separate consecutive consonants (e.g. `t's` → `ትስ`).
- **Customizable Labialized Letter Shortcuts**: Type 25 labialized characters (`ኋ`, `ሏ`, `ሟ`, `ጓ`, etc.) with `Ctrl+Shift+<key>` / `Ctrl+Shift+Alt+<key>`, with an interactive shortcut editor on the Shortcuts page and a desktop keyboard settings launcher (replacing system shortcut modification).
- **Updated Default Layout**: Fresh installs, **Restore Default**, and **Reset all to default** ship with the new vowel sequences (`e, u, i, a, ee, o`), `Shift+S` (`ሸ`), `X` (`ሠ`), `ch`, `ts`, and `'` break key; existing user layouts are never modified automatically.

## Install Command

```bash
sudo apt install ./geezkey_1.2.0.rc1-1_all.deb
ibus restart
```

Then open **Settings > Keyboard > Input Sources**, add **Amharic → GeezKey (Amharic)**, and switch input sources using your desktop shortcut (e.g., `Super+Space`).

## Compatibility & Tested Environments

Tested: Ubuntu (GNOME, Wayland). Expected to work: other Debian-based distros with a Wayland session, Python 3.11+, GTK 4, libadwaita 1.4+ and IBus 1.5 (for example Ubuntu 24.04 or newer).

## Known Limits

Not supported in this release candidate: X11 sessions (typed keys can map to the wrong letters, a fix is in progress); Ubuntu 22.04, Debian 12 and Linux Mint 21 (libraries too old); Fcitx5 (GeezKey needs IBus). The "On-Screen Keyboard" switch does nothing yet. Only the Normal and Shift layers are customizable.
