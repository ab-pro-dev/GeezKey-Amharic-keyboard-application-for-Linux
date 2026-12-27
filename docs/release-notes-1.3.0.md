# GeezKey 1.3.0

Type Amharic your way on Linux. Choose which keys produce each letter,
customize vowel sequences and save your own layouts.

## New in 1.3.0

- Practice on Home. Type `selam` to write **ሰላም** and watch the vowel guide follow your keystrokes.
- Select a consonant in Keyboard Layout to see its forms and the matching key combinations.
- Find your layouts, assignments and shortcuts in a sidebar that folds away on narrow windows.
- Spot vowel keys in amber and the selected key in indigo. The desktop and website now share the G and ግ logo.

The typing engine and layout format are unchanged. [Try the browser demo](https://geezkey.vercel.app/#try) or [see the GNOME setup guide](https://geezkey.vercel.app/#setup).

## Install or upgrade

See the [installation page](https://ab-pro-dev.github.io/geezkey-apt/) for
repository instructions. For local downloads, use the matching command.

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
