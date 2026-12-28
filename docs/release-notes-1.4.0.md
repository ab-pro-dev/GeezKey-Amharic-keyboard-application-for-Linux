# GeezKey 1.4.0

Type `bua` for **ቧ**, `lua` for **ሏ** or `Tua` for **ጧ**. Hold Shift only for the capital T.

- Add spellings in **Key Assignments → Typing rules**. For example, assign `bwa` to ቧ and keep `bua` too.
- Change one character in a family, including its eighth form, or replace the entire family.
- Edit keys, rules, vowels and consonants in separate tabs. Preview a sequence before applying it and save all changes together with Ctrl+S.

**Upgrading from 1.3** — GeezKey no longer intercepts Ctrl+Shift letter shortcuts. Applications receive those combinations. Use typing rules to set up your preferred spellings. Input switching help is now in Preferences.

[Try the browser demo](https://geezkey.vercel.app/#try) or [set up the signed package repository](https://ab-pro-dev.github.io/geezkey-apt/).

## Local downloads

| System | Command |
| --- | --- |
| Ubuntu, Debian, Kali | `sudo apt install ./geezkey.deb` |
| Fedora | `sudo dnf install ./geezkey.rpm` |
| Arch Linux | `sudo pacman -U ./geezkey.pkg.tar.zst` |

Download SHA256SUMS alongside your package. Run
`sha256sum --check --ignore-missing SHA256SUMS` before installation and
confirm your file reports OK.

Sign out and back in. Add **GeezKey (Amharic)** to GNOME input sources or
use `ibus-setup` on standalone IBus desktops. Switch to GeezKey, type
`selam` and press Space to get **ሰላም**. Existing layouts are preserved.

## Compatibility and feedback

GeezKey needs IBus, GTK 4.6+, Libadwaita 1.4+ and Python 3.11+. Fcitx5
is unsupported. Desktop session integration varies. For help, run
`geezkey --diagnose` and [report the issue](https://github.com/ab-pro-dev/geezkey-apt/issues).
Include the distribution, desktop, session type and affected app. Remove
personal information before posting.
