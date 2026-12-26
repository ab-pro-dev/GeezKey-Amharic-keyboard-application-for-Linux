# GeezKey 1.2.0-rc4

This release candidate adds Fedora and Arch Linux packages alongside the
Debian package. It also makes it easier to check why GeezKey is missing
from your desktop's input sources.

## Install or upgrade

Download one package from the release assets. In the download folder,
run the command for your distribution.

| Distribution | Command |
| --- | --- |
| Ubuntu, Debian, Kali | `sudo apt install ./geezkey.deb` |
| Fedora | `sudo dnf install ./geezkey.rpm` |
| Arch Linux | `sudo pacman -U ./geezkey.pkg.tar.zst` |

The package manager reads the version inside the file. If you already have
a file with the same name, download the new package into an empty folder.
These commands install local files. They do not enable a package repository.

### Verify your download

Save `SHA256SUMS` from this release next to the downloaded package. Run
`sha256sum --check --ignore-missing SHA256SUMS` in that folder before
installing. Confirm that your package name appears with `OK`. If it fails,
discard that download and fetch the package and checksum file again.

## Changes since RC3

- GeezKey can check the active IBus engine on desktops without GNOME settings.
- The Shortcuts page detects keyboard settings tools for GNOME, KDE Plasma,
  XFCE and Cinnamon.
- Run `geezkey --diagnose` to check desktop settings, required libraries,
  the IBus component file and live engine registration, even if the GTK
  application cannot open.
- Manual installations can register the engine under a user or system
  prefix with `scripts/install_ibus_component.py`. Native packages already
  include the registration file.

## Try typing Amharic

1. Log out and back in or run `ibus restart` in your desktop session.
2. On GNOME, add **GeezKey (Amharic)** under **Settings > Keyboard > Input Sources**.
   With standalone IBus, run `ibus-setup` and add it under **Input Method**.
3. Switch to GeezKey. In a text editor with the default layout, type
   `selam` and press Space. Expect **ሰላም** followed by a space.

GeezKey requires IBus. Automated package tests cannot confirm input switching
or typing in a live desktop session. Reports from Kali XFCE, Fedora, Arch
Linux and CachyOS are especially useful. CachyOS has not been verified.

If a step fails, include your distribution, desktop, X11 or Wayland session,
application and the step that failed. Review `geezkey --diagnose` output
for personal paths before sharing it.
