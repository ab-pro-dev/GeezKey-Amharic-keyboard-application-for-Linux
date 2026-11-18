# GeezKey Architecture & Security Design

This document details the software architecture, component data flow, state machine, hot-reload mechanism, and security/privacy guarantees of GeezKey.

---

## Architecture Overview

GeezKey consists of four primary components:

```
┌────────────────────────────────────────────────────────┐
│               GTK 4 / Libadwaita App                   │
│ (Home, Layout, Assignments Editor, Shortcuts, Prefs)   │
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
│  │                  Compose Engine                  │  │
│  │   (pure state machine, vowel compose & timeout)  │  │
│  └──────────────────────────────────────────────────┘  │
└─────────────────────────┬──────────────────────────────┘
                          │ (commits mapped text & preedit)
                          ▼
                  Focused Application
```

### 1. Desktop GUI Application (`geezkey.app`, `geezkey.main`)
Built using Python, GTK 4, and Libadwaita (`Adw`). It provides the graphical frontend for inspecting system integration status, editing key assignments with letter pickers, managing layout files, and configuring preferences (such as theme and compose wait time). It gracefully falls back to standard GTK 4 widgets if Libadwaita is unavailable.

### 2. Configuration & Layout Manager (`geezkey.core.*`)
Composed of `config_manager.py`, `layout_manager.py`, `layout_v2.py`, `v2_editor.py`, and `validation.py`.
- **Pure Python standard library**: Zero dependencies on GTK, GObject, or IBus.
- **Atomic file operations**: Writes configuration and layout files atomically using temporary files and filesystem replace operations.
- **Strict schema validation**: Validates all JSON data before loading or saving.
- **V2 Editor Session (`V2LayoutEditSession`)**: Manages in-memory state for editing layouts, supporting family assignment, single form modification, key resets, duplicate family detection, and save/discard operations.

### 3. Compose Engine (`geezkey.core.compose_engine`)
A lightweight, testable state machine module:
- Implements the vowel-combination typing rules and transitions between `IDLE`, `PENDING_CONSONANT`, and `PENDING_VOWEL` states.
- Pure declarative timer actions: Key processing returns a `ComposeAction` containing `commit_text`, `preedit_text`, `handled`, and `timer_action` (`START`, `CANCEL`, or `NONE`).
- Does not interact with OS clocks, threads, or UI frameworks directly; all timer and preedit actions are executed by the hosting wrapper.
- **Shortcut Passthrough**: If `ctrl`, `alt`, or `meta` (Super) is active, pending text is committed immediately and `handled=False` is returned, allowing desktop application shortcuts (such as `Ctrl+C`, `Ctrl+V`, `Alt+Tab`) to pass through untouched.

### 4. IBus Engine Service (`geezkey.ibus.engine`)
A background service registered on the D-Bus session bus as `org.freedesktop.IBus.GeezKey`:
- Instantiated by the system `ibus-daemon` upon request.
- Translates Linux evdev keycodes to canonical key names.
- Wraps `ComposeEngine`, scheduling OS timers with `GLib.timeout_add` and `GLib.source_remove`.
- Displays pending characters as underlined inline preedit text (`IBus.AttrType.UNDERLINE`) in compatible client applications.
- Commits text to the focused application via `IBus.Text`.

---

## GTK-Free Testable Core

A core architectural principle of GeezKey is the strict separation between user interface and business logic:
- `geezkey.core.config_manager`: Config directory initialization, layout file I/O, backup management.
- `geezkey.core.layout_manager`: Layout creation, import, export, activation, migration, and signature calculation.
- `geezkey.core.layout_v2`: Layout schema v2 validation, default tables, and in-memory v1-to-v2 conversion.
- `geezkey.core.v2_editor`: In-memory editing session model for layout customization.
- `geezkey.core.compose_engine`: Pure state machine for vowel-combination typing.
- `geezkey.core.compose_settings`: Validation and clamping for compose timeout settings.
- `geezkey.services.autostart_service`: XDG desktop entry creation and path resolution.
- `geezkey.services.input_source_service`: Pure parsing of desktop input sources and IBus component search.

None of these modules import `Gtk`, `Gdk`, `Adw`, or `IBus`. They execute without a display server and are 100% unit-testable in automated test runners.

---

## Dialogs & UI Architecture

The layout editor uses dedicated dialog components in `geezkey.app.letter_picker_dialog`:
- `FamilyPickerDialog`: Modal dialog presenting a grid of all 37 Ethiopic consonant families with a real-time search field supporting phonetic sound queries (e.g., `sh`, `ch`, `ts`).
- `SingleLetterPickerDialog`: Modal dialog presenting the individual forms of a family, allowing surgical replacement of a single order.
- `DirectEntryPickerDialog`: Modal dialog allowing text entry of direct characters with quick-selection buttons for standard Ethiopic punctuation marks (`፡`, `።`, `፣`, `፤`, etc.).

---

## One-Time Migration (`migrate_to_vowel`)

To ensure seamless upgrades from version 1.0.0-rc1:
- On startup, `migrate_to_vowel` inspects the active layout.
- If the active layout is an older v1 layout or missing:
  1. A safety backup of `config.json` is created at `config.json.pre-vowel.bak`.
  2. The bundled v2 vowel layout is installed under `layouts/vowel.json`.
  3. `current_layout` is updated to `vowel`.
  4. `migrated_to_vowel` is set to `True` in preferences.
  5. The updated `config.json` is saved atomically.
- Existing legacy layout files on disk are never deleted or modified.

---

## Engine Hot-Reload Mechanism

IBus engines are separate, long-running daemon processes. To allow instantaneous layout switching, key assignment editing, and wait time adjustment without restarting the engine, GeezKey uses a timestamp signature check:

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
   - If the signature differs from the previously loaded signature, the engine reloads the layout and timeout setting (`compose_timeout_ms`) from disk into a fresh `ComposeEngine`.
   - If loading fails for any reason (e.g., file unreadable or malformed), the engine catches the exception, logs the error, and **retains the existing valid engine**, ensuring typing is never blocked or interrupted.
   - **Zero Per-Key Overhead**: Key press events (`do_process_key_event`) never perform disk I/O; they only interact with the in-memory state machine.

---

## Security & Privacy Design

### 1. Least Privilege
GeezKey runs entirely within the user's desktop session. It requires **no root privileges** and no `sudo` access during runtime.

### 2. Pure Data (No Code Execution)
All layout files, backups, and configurations are stored in strict JSON format. Layouts are parsed with `json.load()` and validated against an explicit schema. They contain only static character mappings; no code or scripts are ever executed from layout files.

### 3. Denial of Service Protection
- Layout imports enforce a strict **1 MB file size limit** before parsing, protecting against memory exhaustion attacks.
- Input validation rejects path traversal attempts (e.g., `../`, `/`).

### 4. No Network Activity
GeezKey has no networking dependencies, includes no telemetry or analytics, and does not make external network requests.

### 5. Keystroke Privacy (Zero Keystroke Logging by Default)
- By default, GeezKey **never logs keycodes, key names, modifier states, or typed/committed text**.
- The log file `~/.cache/geezkey/engine.log` records only lifecycle events (engine startup, enable/disable, layout reload, errors).
- **Debug Mode**: Per-key logging is enabled **only** when the environment variable `GEEZKEY_DEBUG=1` is explicitly set in the engine process's environment. This mode must only be used temporarily during development or debugging.
  *(Note: Because IBus engines are launched by the desktop session's IBus daemon on Wayland, setting environment variables in user shell profiles like `~/.profile` may not propagate to the engine process. To debug the engine, run `GEEZKEY_DEBUG=1 /usr/bin/geezkey-engine --ibus` directly in a terminal session).*
- **Hot-Path Efficiency**: The `GEEZKEY_DEBUG` flag is read once at module load time into a boolean variable; `os.environ` is not queried per key press.

### 6. Restrictive File Permissions
- `~/.cache/geezkey/`: Created with mode `0700` (`drwx------`, accessible by owner only).
- `~/.cache/geezkey/engine.log`: Created and maintained with mode `0600` (`-rw-------`, readable and writable by owner only).
- When `engine.log` exceeds 1 MB, it rotates to `engine.log.1`, which also maintains `0600` permissions.

---

## Tested Environments

GeezKey has been tested and verified in the following environment:
- **Operating System**: Ubuntu 26.04.1 LTS (Resolute Raccoon)
- **Session Type**: Wayland
- **Desktop Environment**: GNOME (ubuntu:GNOME)
- **Python Version**: 3.14.4
- **Verification**: Package installation (`.deb`), upgrade over an older package (such as 1.0.0-rc1), package removal, engine registration in IBus, input source switching, text typing in a GTK text editor, a web browser field, and a terminal emulator, background autostart, layout switching, and automated test suite.

### Untested Environments

The following environments have **not** been tested:
- X11 display server sessions
- Other Linux distributions (Debian, Linux Mint, Kali Linux, Fedora, etc.)
- Other desktop environments (KDE Plasma, XFCE, MATE, Cinnamon, etc.)
- Electron-based desktop applications
- Applications without preedit support

---

## Known Limitations

- **Labialized letters**: Typing for the labialized "w" letters (for example ጓ ቋ ኳ ሏ ሟ ሷ ቧ) is not implemented yet (the layout file format already has room for the "w" series).
- **Fixed vowel keys**: The vowel keys (`A`, `U`, `I`, `E`, `O`) are fixed in this version and cannot be edited in the UI.
- **No application icon**: The application does not yet bundle custom icon artwork and uses generic system/settings icons.
- **On-Screen Keyboard**: The "On-Screen Keyboard" switch in Preferences is currently a preview setting that only stores a configuration value; no virtual on-screen keyboard is implemented yet.
- **Autostart file persistence**: Removing the package (`sudo apt remove geezkey`) removes system binaries but leaves user files intact, including `~/.config/geezkey/`, `~/.cache/geezkey/`, and `~/.config/autostart/geezkey.desktop` (which must be deleted manually if autostart was enabled).
- **Shortcuts page**: The Shortcuts page configures GNOME's desktop-wide input switching shortcut (`org.gnome.desktop.wm.keybindings switch-input-source`). It only works on GNOME and has no effect on other desktop environments.
- **No layout deletion in GUI**: The application does not currently have a "Delete Layout" button. To remove a layout, delete its JSON file manually from `~/.config/geezkey/layouts/`.
- **Layer support**: Only the `base` and `shift` layers are supported. Modifiers like `Ctrl`, `Alt`, and `Super` (Meta) immediately finish any pending letter and pass through to preserve desktop application shortcuts.
