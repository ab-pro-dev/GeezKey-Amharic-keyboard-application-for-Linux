# Installation & Setup Guide

This guide covers installing, configuring, upgrading, launching, and uninstalling GeezKey on Linux.

## Install or upgrade

GeezKey requires a Linux desktop using IBus, Python 3.11 or newer, PyGObject,
GTK 4.6 or newer and Libadwaita 1.4 or newer. Your package manager resolves
dependencies from your configured repositories. GeezKey does not support Fcitx5.

Choose the package for your distribution from [GitHub Releases](https://github.com/ab-pro-dev/GeezKey-Amharic-keyboard-application-for-Linux/releases).
Open a terminal in the folder containing the download and run **one** command.

| Distribution | Install or upgrade |
| --- | --- |
| Ubuntu, Debian, Kali | `sudo apt install ./geezkey.deb` |
| Fedora | `sudo dnf install ./geezkey.rpm` |
| Arch Linux | `sudo pacman -U ./geezkey.pkg.tar.zst` |

The `./` selects the file in your current folder. The shorter command
`sudo apt install geezkey` only works if a configured APT repository provides
GeezKey. Downloading a release does not add a repository.

Starting with RC4, each download keeps the same filename across versions.
For upgrades, use a fresh download folder to avoid installing an older copy.
The version is stored inside the package. Earlier releases use versioned
filenames, so substitute the name of the file you downloaded.

Native packages install the app, engine, desktop launcher and IBus registration.
Continue to [Enabling the Engine](#enabling-the-engine). For source builds,
see the [packaging guide](../packaging/README.md).

### Upgrading from 1.0.0-rc1

On first launch with an active v1 layout, GeezKey backs up your configuration
to `~/.config/geezkey/config.json.pre-vowel.bak` and switches to the v2
`vowel` layout. It creates `~/.config/geezkey/layouts/vowel.json` only if
missing. The engine can still read your original v1 layouts. The graphical
editor edits v2 layouts only.

## Registering a manual installation

Native packages already install the component XML. For a manual installation,
run the matching command from the source checkout after installing
`geezkey-engine`. The helper checks the executable and refuses to overwrite
an existing XML file.

| Engine location | Command |
| --- | --- |
| `~/.local/bin/geezkey-engine` | `python3 scripts/install_ibus_component.py --user` |
| `/usr/local/bin/geezkey-engine` | `sudo python3 scripts/install_ibus_component.py --prefix /usr/local` |
| `/usr/bin/geezkey-engine` | `sudo python3 scripts/install_ibus_component.py --prefix /usr` |

The XML goes under `share/ibus/component` in the selected prefix. User installs
respect `XDG_DATA_HOME`. Use `--component-dir /absolute/directory` for a custom
destination. Packagers can add `--destdir /absolute/staging/root` to stage the
XML with the final executable path.

GeezKey checks conventional user and XDG data directories for the file.
IBus may only scan its system directory by default. If the file is found but
the engine is missing, set `IBUS_COMPONENT_PATH` in the desktop session
environment **before IBus starts**. It replaces the search list, so retain
the existing directories. For example, for a user install on a system using
`/usr/share/ibus/component`, use

```sh
export IBUS_COMPONENT_PATH="${XDG_DATA_HOME:-$HOME/.local/share}/ibus/component:${IBUS_COMPONENT_PATH:-/usr/share/ibus/component}"
```

For a local prefix, substitute `/usr/local/share/ibus/component` for the
first directory. Avoid duplicate GeezKey registrations. Log out and back in
after changing the session environment. Setting the variable in a terminal
alone does not update an already running desktop daemon.

## Enabling the Engine

After installing or upgrading the package, ensure the IBus daemon recognizes the component:

1. **Restart the IBus daemon**:
   ```bash
   ibus restart
   ```
   *(Alternatively, log out of your desktop session and log back in.)*

2. **Verify component registration**:
   Check that `geezkey` is visible to IBus:
   ```bash
   ibus list-engine | grep geezkey
   ```
   You should see `geezkey - GeezKey (Amharic)`.
   Run `geezkey --diagnose` to compare the XML location with live registration.

3. Add **GeezKey (Amharic)** as an input method.
   - On GNOME, open **Settings > Keyboard > Input Sources**, choose **Add** and search for **Amharic**.
   - On desktops using standalone IBus, run `ibus-setup`, open **Input Method** and choose **Add**. If IBus is inactive, enable it in your desktop's input method settings and sign back in.

4. Switch to GeezKey using your desktop or IBus input switcher. With the
   default layout, type `selam` followed by a space in a text editor. You
   should see **ሰላም** followed by a space.

## Launching GeezKey

You can launch the configuration app in several ways:
- **Application Menu**: Search for "GeezKey" in your desktop application launcher.
- **Terminal**: Run `geezkey`.
- **Start Minimized**: Run `geezkey --minimized` (or `-m`) to start GeezKey in the background without opening the window.
- **Install Vowel Layout via CLI**: Run `geezkey --install-vowel-layout` as an advanced option that adds the bundled vowel layout as "vowel" without opening a window.
- **Diagnose an installation**: Run `geezkey --diagnose` to inspect the distribution, desktop session, display server, GTK/Libadwaita/IBus bindings, IBus component, and engine registration.

## Configuring Autostart

GeezKey can automatically start in the background when you log in:
1. Open GeezKey and navigate to the **Preferences** page.
2. Under **Startup**, toggle **Launch on Login** to ON.

This creates a user-level autostart entry at `~/.config/autostart/geezkey.desktop` with the `--minimized` flag.

## Uninstalling GeezKey

| Distribution | Remove the package |
| --- | --- |
| Ubuntu, Debian, Kali | `sudo apt remove geezkey` |
| Fedora | `sudo dnf remove geezkey` |
| Arch Linux | `sudo pacman -R geezkey` |

### Complete Cleanup

Removing the package leaves your personal files in place. **The following
commands permanently delete your layouts, settings, backups and logs.**
Export any layouts you want to keep first.

```bash
# Remove user configuration, backups, and custom layouts
rm -rf ~/.config/geezkey

# Remove engine logs
rm -rf ~/.cache/geezkey

# Remove login autostart entry (if enabled)
rm -f ~/.config/autostart/geezkey.desktop
```

## Tested Environments

Earlier releases were tested in a live desktop session with the following setup.
- **Operating System**: Ubuntu 26.04.1 LTS (Resolute Raccoon)
- **Display Server / Session Type**: Wayland
- **Desktop Environment**: GNOME (ubuntu:GNOME)
- **Python Version**: 3.14.4
- **Verified Operations**: Package installation (`.deb`), upgrade over an older package (such as 1.0.0-rc1), package removal, engine registration in IBus, input source switching, text typing in a GTK text editor, a web browser field, and a terminal emulator, background autostart, layout switching, and automated test suite.

### Cross-distribution verification

The [five Linux CI jobs](https://github.com/ab-pro-dev/GeezKey-Amharic-keyboard-application-for-Linux/actions/runs/51844604063)
passed on commit `dd67ba2` before the RC4 version change. Ubuntu 24.04,
Debian trixie, Kali rolling, Fedora 44 and Arch Linux each built and installed
their own package in a container. Tests covered the IBus registry, application
logic and GTK widgets under Xvfb. These jobs did not test a shared release
download across distributions or typing in a logged-in desktop.

For RC4 the local Debian build passed, APT simulated upgrading RC3 to RC4,
and all 666 local tests passed. RC4 package checks across distributions and
live desktop tests are still pending. CachyOS was outside the CI matrix.
Only its live image was inspected.

### Desktop checks for each target

1. Use a fresh test account. Record the package version, distribution, desktop
   and session type from the package manager and `geezkey --diagnose`.
2. Follow the activation steps above. On XFCE with IBus configured, open
   `ibus-setup` and add GeezKey under Input Method. Check `ibus engine`
   after switching to GeezKey and again after switching back.
3. In an editor, browser field and unsubmitted terminal line, type `selam`
   followed by a space. Expect ሰላም followed by a space. Press `h` then
   Backspace before the timeout and confirm no character reappears.
4. Duplicate the default layout, assign the ለ family to H, save, activate
   the copy and refocus the editor. Confirm `he` gives ለ. Switch back to
   the default and verify `he` gives ሀ. Reopen GeezKey to check persistence.
5. Record each result separately, including the application and any failed
   step. Verify package removal in the disposable test environment.

Please include the desktop and session type when reporting results. Testing
is especially useful on XFCE/X11, KDE Plasma, and in Electron applications
or applications without preedit support.

## Known Limitations

- **IBus only**: Requires the IBus input method framework.
- **On-screen keyboard** is unavailable.
- **Autostart file persistence**: Removing the package removes system binaries but leaves user files intact, including `~/.config/geezkey/`, `~/.cache/geezkey/`, and `~/.config/autostart/geezkey.desktop` (which must be deleted manually if autostart was enabled).
- **Input source switching**: Switching between English and Amharic uses your desktop's input-source controls (e.g., `Super+Space` or the top-bar language indicator). GeezKey does not modify system input-switching shortcuts.
- **Layer support**: Only the `base` and `shift` layers are supported. Modifiers like `Ctrl`, `Alt`, and `Super` (Meta) immediately finish any pending letter and pass through to preserve desktop application shortcuts (except configured `Ctrl+Shift` / `Ctrl+Shift+Alt` letter shortcuts).
