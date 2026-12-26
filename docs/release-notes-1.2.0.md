# GeezKey 1.2.0

GeezKey adds Amharic typing to Linux applications through IBus. The 1.2 series
brings customizable vowel families, single-press Backspace cancellation,
desktop input status detection and native Debian, Fedora and Arch packages.
The typing engine is unchanged from RC4.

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
