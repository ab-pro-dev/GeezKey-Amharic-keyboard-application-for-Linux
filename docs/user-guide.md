# GeezKey User Guide

GeezKey is a customizable Amharic keyboard input method and layout management tool for Linux.

## Application Pages

GeezKey organizes its interface into six navigation pages:

### 1. Home
The Home page provides an overview of your input method and configuration status:
- **Input Mode**: Live display of the current active input source (English or Amharic/GeezKey), automatically updating when you switch sources with your desktop shortcut.
- **Active Layout**: Displays the active layout name (e.g., `default`).
- **Available Layouts**: List of all layouts installed in `~/.config/geezkey/layouts/`. Allows you to create new layouts, import, export, activate, or restore defaults.
- **IBus Integration Status**:
  - **Component XML**: Displays whether the IBus component XML was found (`Installed (<path>)`) or not found (`Not installed (searched: <dirs>)`).
  - **IBus Engine**: Displays whether the engine is registered in `ibus list-engine`.

### 2. Keyboard Layout
Displays a visual, read-only representation of the currently active keyboard layout. A layer switcher allows toggling between the **Base** layer and the **Shift** layer to inspect character assignments across standard keyboard rows.

### 3. Key Assignments
An interactive editor for modifying key mappings of the active layout:
- Select the target layer (**Base** or **Shift**).
- Choose any standard key from the key selector.
- Enter a single Amharic or Ethiopic character in the text entry field.
- Click **Save** to write the change to the layout JSON file.
- The engine automatically reloads the updated mappings the next time you focus a text field.

### 4. Shortcuts
Inspects and manages your desktop's input switching shortcut:
- Displays current GNOME and IBus switching shortcuts.
- Allows specifying a new shortcut for GNOME's input source switching (`org.gnome.desktop.wm.keybindings switch-input-source`).
- Detects potential keybinding conflicts with existing shortcuts.
- Backs up your original shortcut in `config.json` and provides a **Restore** button to revert changes.
*(Note: This page modifies GNOME's desktop-wide input switcher; it does not assign a direct hotkey to GeezKey alone.)*

### 5. Preferences
Configures application behavior and appearance:
- **Theme**: Select between **System**, **Light**, and **Dark** themes. The color scheme updates live across the application and persists to `config.json`.
- **On-Screen Keyboard**: A preview toggle that saves a boolean setting (`enable_osk`) to `config.json`. *(Note: A virtual on-screen keyboard is not implemented in version 1.0.)*
- **Launch on Login**: Enables or disables background startup by managing `~/.config/autostart/geezkey.desktop`.

### 6. About
Displays version information (`1.0.0rc1`), application description, MIT license reference, and link to the source repository.

---

## Layout Management

Layouts are stored as JSON files in `~/.config/geezkey/layouts/`. The Home page provides full layout management:

- **New...**: Prompts for a layout name and creates a new layout file by duplicating the currently active layout.
- **Import...**: Opens a file chooser to import a valid `.json` layout file. The file is validated against the schema, checked for 1 MB maximum size, and saved to your layouts folder. If a naming collision occurs, you are prompted to provide a unique name.
- **Export...**: Exports any available layout to an external `.json` file with formatted UTF-8 encoding.
- **Set Active**: Sets the chosen layout as the active typing layout in `config.json`.
- **Restore Default**: Restores the bundled factory default layout. The existing `default.json` is safely backed up to `default.json.bak` before restoring.

---

## Engine Hot-Reload

When you edit a layout or switch the active layout in the GeezKey application, **you do not need to restart the engine or log out**.

The engine computes a fast layout signature (active layout name and modification timestamps) whenever an input focus-in or engine-enable event occurs. If the signature changes, the mapping engine reloads the layout in memory instantly with zero per-key file access overhead.

---

## Keyboard Shortcuts & Command Line

- **Quit Application**: Press `Ctrl+Q` to exit the GeezKey application.
- **Start Minimized**: Run `geezkey --minimized` (or `-m`) to start GeezKey in the background without presenting a window.

---

## File Locations

- `~/.config/geezkey/config.json`: General configuration, active layout name (`current_layout`), and preferences.
- `~/.config/geezkey/layouts/`: User layout JSON files (e.g., `default.json`).
- `~/.config/geezkey/layouts/default.json.bak`: Backup created when restoring default layout.
- `~/.cache/geezkey/engine.log`: Engine activity log file (permissions `0600`).
- `~/.config/autostart/geezkey.desktop`: Autostart desktop entry (created when "Launch on Login" is enabled).

---

## Layout JSON Format

Layouts follow schema version 1. Below is a minimal example layout file using Amharic characters:

```json
{
  "schema_version": 1,
  "name": "Custom Amharic Layout",
  "description": "Example layout mapping keys to Ethiopic characters",
  "layers": {
    "base": {
      "KEY_A": "ሀ",
      "KEY_B": "በ",
      "KEY_C": "ጨ",
      "KEY_D": "ደ",
      "KEY_E": "ዐ"
    },
    "shift": {
      "KEY_A": "ሃ",
      "KEY_B": "ቡ",
      "KEY_C": "ጩ",
      "KEY_D": "ዱ",
      "KEY_E": "ዑ"
    }
  }
}
```

### Format Rules
- `schema_version` must be integer `1`.
- `name` is required (string up to 64 characters).
- `layers` must define `base` and optional `shift`.
- Keys must match valid Linux evdev names (e.g., `KEY_A` through `KEY_Z`, `KEY_0` through `KEY_9`, punctuation keys).
- Values must be single UTF-8 characters.

---

## Troubleshooting

### 1. GeezKey does not appear in input source list
- Verify the IBus component XML is installed:
  ```bash
  ls -l /usr/share/ibus/component/geezkey.xml
  ```
- Restart IBus:
  ```bash
  ibus restart
  ```
- Check that IBus lists the engine:
  ```bash
  ibus list-engine | grep geezkey
  ```

### 2. Typing does not produce Amharic characters
- Confirm GeezKey is the active input source by checking the top bar or running:
  ```bash
  ibus engine
  ```
  It should output `geezkey`.
- Check `~/.cache/geezkey/engine.log` for any engine errors.

### 3. Engine Logs
The engine logs lifecycle events, layout reloads, and error messages to:
```bash
~/.cache/geezkey/engine.log
```
- Per-key logging is disabled by default for privacy.
- If the log file exceeds 1 MB, it is automatically rotated to `engine.log.1`.

---

## Tested Environments

GeezKey 1.0.0~rc1 has been tested and verified in the following environment:
- **Operating System**: Ubuntu 26.04.1 LTS (Resolute Raccoon)
- **Session Type**: Wayland
- **Desktop Environment**: GNOME (ubuntu:GNOME)
- **Python Version**: 3.14.4
- **Verification**: Package build (`.deb`), system installation, engine registration in IBus, input source switching, text typing in GTK text editors, background autostart, layout switching, and automated test suite (261 tests).

### Untested Environments

The following environments have **not** yet been tested:
- X11 display server sessions
- Other Linux distributions (Debian, Linux Mint, Fedora, Arch Linux, Kali Linux, etc.)
- Other desktop environments (KDE Plasma, XFCE, MATE, Cinnamon, etc.)
- Web browsers (Firefox, Chrome, Chromium)
- Terminal emulators (GNOME Terminal, Alacritty, Kitty)
- Electron-based desktop applications (VS Code, Slack, Discord)

---

## Known Limitations

- **Direct mapping only**: Version 1.0 implements direct key-to-character mapping only. There is no phonetic transliteration or vowel-combination input mode (e.g., typing 'h' followed by 'e' to produce 'ሀ'); phonetic input is planned for a future release.
- **No predictive text**: There is no predictive text, autocomplete, or dictionary lookup; text is entered character by character.
- **No layout deletion in GUI**: The application does not currently have a "Delete Layout" button. To remove a layout, delete its JSON file manually from `~/.config/geezkey/layouts/`.
- **No custom application icon**: The application does not yet bundle custom icon artwork and uses generic system/settings icons.
- **Autostart file persistence**: Removing the package (`sudo apt remove geezkey`) removes system binaries but leaves user files intact, including `~/.config/geezkey/`, `~/.cache/geezkey/`, and `~/.config/autostart/geezkey.desktop` (which must be deleted manually if autostart was enabled).
- **Shortcuts page**: The Shortcuts page configures GNOME's desktop-wide input switching shortcut (`org.gnome.desktop.wm.keybindings switch-input-source`). It does not register an application-specific direct hotkey and has no effect on non-GNOME desktop environments.
- **On-Screen Keyboard**: The "On-Screen Keyboard" switch in Preferences is currently a preview setting that stores a boolean configuration value; no virtual on-screen keyboard is implemented yet.
- **Layer support**: Only the `base` and `shift` layers are supported. Modifiers like `Ctrl`, `Alt`, and `Super` (Meta) immediately pass through to preserve desktop application shortcuts.
