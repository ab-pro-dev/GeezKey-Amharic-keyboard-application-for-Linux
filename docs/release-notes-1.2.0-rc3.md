# GeezKey 1.2.0-rc3 Release Notes

**GeezKey `1.2.0-rc3`** (`1.2.0~rc3-1` Debian package / `1.2.0rc3` Python package) fixes single-press Backspace behavior and introduces customizable standalone vowel-family typing tables for the Normal and Shift layers.

## What's New Since 1.2.0-rc2

- **Immediate Single-Press Backspace Fix**: When Backspace cancels pending preedit input, GeezKey now clears preedit, cancels the compose timer, and consumes **both** the Backspace press and release so nothing leaks to the app and cancelled letters never commit later. When nothing is pending, Backspace passes through untouched to delete the committed letter in one press.
- **New Default Vowel-Family Typing (Customizable)**: With no consonant pending:
  - Plain vowel keys type the **አ** family: `e`=`አ`, `u`=`ኡ`, `i`=`ኢ`, `a`=`ኣ`, `ee`=`ኤ`, `aa`=`እ`, `o`=`ኦ`.
  - Shift + vowel keys type the **ዐ** family: `Shift+e`=`ዐ`, `Shift+u`=`ዑ`, `Shift+i`=`ዒ`, `Shift+a`=`ዓ`, `Shift+e Shift+e`=`ዔ`, `Shift+a Shift+a`=`ዕ`, `Shift+o`=`ዖ`.
  - Both families and their 1-to-3-key sequences are customizable under **Key Assignments > Vowel keys** (**Table for: Consonants / Plain vowels / Shift vowels** and **Change family...**). Consonant typing (`he hu hi ha hee h ho`, `selam`) is unchanged.
- **Backward Compatibility for Existing Layouts**: Layouts that already exist without `standalone_tables` keep their previous behavior (including `Shift+E` typing `እ`). Open **Key Assignments > Vowel keys**, switch to **Plain vowels** or **Shift vowels**, and click **Add table** to opt in with the defaults.

## Install Command

Download `geezkey_1.2.0.rc3-1_all.deb` from GitHub Releases and install it with:

```bash
sudo apt install ./geezkey_1.2.0.rc3-1_all.deb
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
