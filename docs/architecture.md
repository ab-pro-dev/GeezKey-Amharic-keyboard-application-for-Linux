# GeezKey Architecture & Security Design

This document details the software architecture, component data flow, hot-reload mechanism, and security/privacy guarantees of GeezKey.

## Architecture Overview

GeezKey consists of four primary components:

```
┌────────────────────────────────────────────────────────┐
│               GTK 4 / Libadwaita App                   │
│   (Home, Layout, Assignments, Shortcuts, Preferences)  │
└─────────────────────────┬──────────────────────────────┘
                          │ (writes config.json & layouts)
                          ▼
┌────────────────────────────────────────────────────────┐
│                 Configuration Manager                  │
│       (~/.config/geezkey/config.json & layouts/)       │
└─────────────────────────┬──────────────────────────────┘
                          │ (reads active layout & timestamps)
                          ▼
┌────────────────────────────────────────────────────────┐
│                   IBus Engine Service                  │
│               (org.freedesktop.IBus.GeezKey)           │
│  ┌──────────────────────────────────────────────────┐  │
│  │                  Mapping Engine                  │  │
│  │         (in-memory base & shift lookup)          │  │
│  └──────────────────────────────────────────────────┘  │
└─────────────────────────┬──────────────────────────────┘
                          │ (commits mapped text)
                          ▼
                  Focused Application
```

### 1. Desktop GUI Application (`geezkey.app`, `geezkey.main`)
Built using Python, GTK 4, and Libadwaita (`Adw`). It provides the graphical frontend for inspecting system integration status, editing layout assignments, managing layout files, and configuring preferences. It gracefully falls back to standard GTK 4 widgets if Libadwaita is unavailable.

### 2. Configuration & Layout Manager (`geezkey.core.*`)
Composed of `config_manager.py`, `layout_manager.py`, and `validation.py`.
- **Pure Python with standard library only**: Has zero dependencies on GTK, GObject, or IBus.
- **Atomic file operations**: Writes configuration files atomically using temporary files and directory replacements.
- **Strict schema validation**: Validates all JSON data before loading or saving.

### 3. Mapping Engine (`geezkey.core.mapping_engine`)
A lightweight, in-memory translation module.
- Loads the active layout's `base` and `shift` dictionaries.
- Resolves key names (`KEY_A`, `KEY_1`, etc.) and modifier flags (`shift`, `ctrl`, `alt`, `meta`) into target characters.
- **Shortcut Passthrough**: If `ctrl`, `alt`, or `meta` (Super) is active, `resolve()` immediately returns `None`, allowing desktop application shortcuts (such as `Ctrl+C`, `Ctrl+V`, `Alt+Tab`) to pass through untouched.

### 4. IBus Engine (`geezkey.ibus.engine`)
A background service registered on the D-Bus session bus as `org.freedesktop.IBus.GeezKey`:
- Instantiated by the system `ibus-daemon` upon request.
- Translates Linux evdev keycodes to canonical key names.
- Queries `MappingEngine.resolve()` and commits characters to the focused application via `IBus.Text`.

---

## GTK-Free Testable Core

A core architectural principle of GeezKey is the strict separation between user interface and business logic:
- `geezkey.core.config_manager`: Config directory initialization, layout file I/O, backup management.
- `geezkey.core.layout_manager`: Layout creation, import, export, activation, and signature calculation.
- `geezkey.core.validation`: Pure data validation against schema version 1.
- `geezkey.core.mapping_engine`: In-memory key mapping and modifier resolution.
- `geezkey.services.autostart_service`: XDG desktop entry creation and path resolution.
- `geezkey.services.input_source_service`: Pure parsing of desktop input sources and IBus component search.

None of these modules import `Gtk`, `Gdk`, `Adw`, or `IBus`. They execute without a display server and are 100% unit-testable in automated test runners.

---

## Engine Hot-Reload Mechanism

IBus engines are separate, long-running daemon processes. To allow instantaneous layout switching and editing without restarting the engine, GeezKey uses a timestamp signature check:

1. **Signature Calculation**:
   `layout_signature(cm)` returns a tuple containing:
   - The active layout name from `config.json`
   - The modification timestamp (`st_mtime_ns`) of `config.json`
   - The modification timestamp (`st_mtime_ns`) of the active layout JSON file

2. **Trigger Points**:
   The engine checks the signature on:
   - `do_focus_in()`: When the user focuses an input text field.
   - `do_enable()`: When the user switches input source to GeezKey.

3. **Reload Execution**:
   - If the signature differs from the previously loaded signature, the engine reloads the layout from disk into a fresh `MappingEngine`.
   - If loading fails for any reason (e.g., file unreadable or malformed), the engine catches the exception, logs the error, and **retains the existing valid mapping engine**, ensuring typing is never blocked or interrupted.
   - **Zero Per-Key Overhead**: Key press events (`do_process_key_event`) never perform disk I/O; they only perform dictionary lookups in the pre-loaded in-memory engine.

---

## Security & Privacy Design

### 1. Least Privilege
GeezKey runs entirely within the user's desktop session. It requires **no root privileges** and no `sudo` access during runtime.

### 2. Pure Data (No Code Execution)
All layout files, backups, and configurations are stored in strict JSON format. Layouts are parsed with `json.load()` and validated against an explicit whitelist of keys and structure. They contain only static character mappings; no code or scripts are ever executed from layout files.

### 3. Denial of Service Protection
- Layout imports enforce a strict **1 MB file size limit** before parsing, protecting against memory exhaustion attacks.
- Input validation rejects path traversal attempts (e.g., `../`, `/`).

### 4. No Network Activity
GeezKey has no networking dependencies, includes no telemetry or analytics, and does not make external network requests.

### 5. Keystroke Privacy (No Keystroke Logging by Default)
- By default, GeezKey **never logs keycodes, key names, modifier states, or typed/committed text**.
- The log file `~/.cache/geezkey/engine.log` records only lifecycle events (engine startup, enable/disable, layout reload, errors).
- **Debug Mode**: Per-key logging is enabled **only** when the environment variable `GEEZKEY_DEBUG=1` is explicitly set in the engine process's environment. This mode records key presses for troubleshooting purposes and must only be used temporarily during development or debugging. Note that the variable must be set in the environment of the process that launches the engine (for example in `~/.profile` or when launching `geezkey-engine`).
- **Hot-Path Efficiency**: The `GEEZKEY_DEBUG` flag is read once at module load time into a boolean variable; `os.environ` is not queried per key press.

### 6. Restrictive File Permissions
- `~/.cache/geezkey/`: Created with mode `0700` (`drwx------`, accessible by owner only).
- `~/.cache/geezkey/engine.log`: Created and maintained with mode `0600` (`-rw-------`, readable and writable by owner only).
- When `engine.log` exceeds 1 MB, it rotates to `engine.log.1`, which also maintains `0600` permissions.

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
