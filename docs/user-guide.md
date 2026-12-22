# GeezKey User Guide

GeezKey is a customizable Amharic keyboard input method and layout management tool for Linux. It provides natural vowel-combination typing for Ethiopic script alongside a visual desktop application for configuring layouts and preferences.

---

## How Vowel Typing Works

In GeezKey, Amharic characters are typed by pressing a **consonant key followed by a vowel key** within a configurable wait time (default: 1500 ms):

### Consonant + Vowel Combinations
Pressing a consonant key initially displays the consonant's **6th form** (*Sades*, e.g., `ህ`). If a vowel key is pressed before the wait time expires, the character transforms into the corresponding order:

| Combination | Order (Name) | Example with 'h' | Resulting Character |
|:---|:---|:---|:---|
| `h` + `e` | 1st order (*Ge'ez*) | `h` + `e` | **ሀ** |
| `h` + `u` | 2nd order (*Ka'eb*) | `h` + `u` | **ሁ** |
| `h` + `i` | 3rd order (*Sales*) | `h` + `i` | **ሂ** |
| `h` + `a` | 4th order (*Rabe*) | `h` + `a` | **ሃ** |
| `h` + `e` + `e` | 5th order (*Hames*) | `h` + `e` + `e` (double `e`) | **ሄ** |
| `h` alone / timeout | 6th order (*Sades*) | `h` alone (or wait) | **ህ** |
| `h` + `o` | 7th order (*Sabe*) | `h` + `o` | **ሆ** |

### Typing Whole Words (Example: "selam")
To type the word **"selam"** (**ሰላም**):
1. Press `s` then `e` -> produces **ሰ** (1st form of S family).
2. Press `l` then `a` -> produces **ላ** (4th form of L family).
3. Press `m` alone and press space or type the next word -> produces **ም** (6th form of M family).
Result: **ሰላም**

### Standalone Vowels (Two Editable Families)
When a vowel key is pressed without any preceding consonant, GeezKey uses two customizable standalone vowel-family tables:

**Plain vowel keys (`አ` family, Normal layer):**
- `e` alone -> **አ** (1st form)
- `u` alone -> **ኡ** (2nd form)
- `i` alone -> **ኢ** (3rd form)
- `a` alone -> **ኣ** (4th form)
- `e` + `e` (double `e`) -> **ኤ** (5th form)
- `a` + `a` (double `a`) -> **እ** (6th form)
- `o` alone -> **ኦ** (7th form)

**Shift + vowel keys (`ዐ` family, Shift layer):**
- `Shift+e` -> **ዐ** (1st form)
- `Shift+u` -> **ዑ** (2nd form)
- `Shift+i` -> **ዒ** (3rd form)
- `Shift+a` -> **ዓ** (4th form)
- `Shift+e` `Shift+e` -> **ዔ** (5th form)
- `Shift+a` `Shift+a` -> **ዕ** (6th form)
- `Shift+o` -> **ዖ** (7th form)

Existing layouts without `standalone_tables` keep their previous behavior (including `Shift+E` -> **እ**) until you add a table in Key Assignments.

### Timing, Cancelling, and Finishing
- **Preedit Display**: Pending letters are shown underlined in applications that support inline preedit; in an application that does not, the letter simply appears when it is finished.
- **Wait Time Window**: You have until the wait time expires (default 1500 ms) to type a vowel. If the timer expires or you type another consonant, the pending 6th form is committed immediately.
- **Backspace**: Pressing Backspace while a character is pending cancels the pending character and clears the preedit buffer without committing text.
- **Finishing Keys**: Pressing Space, Enter, Tab, an arrow key, punctuation, or a modifier shortcut (`Ctrl`, `Alt`, `Super`) immediately finishes (commits) the pending character first and then performs the key's normal action.

---

## Application Pages

GeezKey organizes its interface into six navigation pages:

### 1. Home
The Home page provides an overview of your input method and configuration status:
- **Status Group**:
  - **Input Mode**: Live display of the current active input source (e.g., `English (US)` or `Amharic (GeezKey)`), automatically updating when you switch sources with your desktop shortcut.
  - **Active Layout**: Displays the active layout name (e.g., `vowel` or `default`).
- **Available Layouts Group**:
  - Displays all installed version 2 layouts found in `~/.config/geezkey/layouts/` (older v1 files are excluded from the list).
  - Each layout row shows an **Active** badge (or a **Set Active** button to switch layouts) and an **Export...** button.
  - Header actions:
    - **New...**: Prompts for a layout name and creates a new layout file by duplicating the active layout.
    - **Import...**: Opens a file chooser to import an external `.json` layout file (validated against schema v2).
    - **Restore Default**: Restores the factory default v2 layout into `~/.config/geezkey/layouts/default.json` (backing up any existing file to `default.json.bak`). The currently active layout remains unchanged.
- **IBus Configuration Status Group**:
  - **Component XML**: Displays whether the IBus component XML is installed on the system.
  - **Engine Registration**: Displays whether the engine is registered in `ibus list-engine`.

### 2. Keyboard Layout
Displays a visual, read-only representation of the currently active keyboard layout. A layer switcher allows toggling between the **Base** layer and the **Shift** layer to inspect character assignments across standard keyboard rows.

### 3. Key Assignments (Layout Editor)
An interactive visual editor for customizing the active keyboard layout:
- **Layer Toggle**: Switch between the **Base Layer** (Normal) and the **Shift Layer**.
- **Key Selector**: Click any key on the visual keyboard to view and edit its assignments in the right-hand panel.
- **7 Form Buttons**: When a key is assigned to a consonant family, the panel displays 7 buttons corresponding to forms 1 through 7 (*Ge'ez* through *Sabe*).
- **Replace Whole Family**: Click **Replace whole family** to open the **Family Picker Dialog**. This displays a grid of 37 Ethiopic consonant families and includes a search bar allowing you to search by sound (for example, typing `sh` finds ሸ, `ch` finds ቸ/ጨ, `ts` finds ጸ/ፀ).
- **Change Single Form**: Click any of the individual form buttons to open the **Single Letter Picker Dialog** and replace just that specific form.
- **Direct Characters & Punctuation**: For keys mapped to direct characters (such as digits and punctuation), the panel shows the character, code point, and Unicode name. Click **Change character** to enter a character or open the **Ethiopic Punctuation Chooser** for quick access to `፡`, `።`, `፣`, `፤`, `፥`, `፦`, `፧`, and `፨`.
- **Empty Keys**: Keys with no assignment display an empty state with buttons to **Assign a family** or **Assign a character**.
- **Action Buttons**:
  - **Clear key**: Clears the assignment for the selected key in the current layer.
  - **Reset key to default**: Reverts the selected key to its assignment in the factory default layout.
  - **Reset all to default**: Reverts all keys across both layers back to factory default values in memory (does not save to disk until you click Save).
- **Save and Discard**:
  - Click **Save** to write your changes to the layout JSON file. The engine reloads changes automatically on your next keystroke or focus.
  - Click **Discard Changes** to revert unsaved in-memory edits.
- **Duplicate Warnings**: A non-blocking banner warns if a consonant family is assigned to multiple keys simultaneously.
- **Vowel Keys Card**: Switch **Table for:** between **Consonants**, **Plain vowels**, and **Shift vowels**. For the two standalone vowel tables, view the 7-character family, click **Change family...** to pick a different Ethiopic family, and customize each form's 1-to-3-key sequence. If an older layout does not have a table for that layer yet, click **Add table** to fill in the defaults. Use **Reset vowel keys** to restore defaults.

### 4. Shortcuts
Explains input-source switching and lets you customize letter shortcuts:
- **Switching between English and Amharic**: Uses your desktop's input-source controls (such as `Super+Space` or the top-bar language indicator). Includes an **Open Keyboard Settings** button to launch your desktop's keyboard settings.
- **Letter shortcuts**: Lists and edits customizable `Ctrl+Shift+<key>` and `Ctrl+Shift+Alt+<key>` shortcuts (for labialized Ethiopic letters like `ኋ`, `ሏ`, `ሟ`, `ጧ`) while GeezKey Amharic input is active.
- *(Note: This page manages GNOME's desktop-wide input switcher; it has no effect on non-GNOME desktop environments).*

### 5. Preferences
Configures application behavior and appearance:
- **Theme**: Select between **System**, **Light**, and **Dark** themes. The color scheme updates live across the application and persists to `config.json`.
- **Compose Wait Time**: Adjust the wait time window for vowel composition (range: 200 ms to 5000 ms, default: 1500 ms). Changes are saved to `config.json` and apply automatically when you click into any text field.
- **On-Screen Keyboard**: A preview toggle that saves a boolean setting (`enable_osk`) to `config.json`. *(Note: A virtual on-screen keyboard is not implemented yet).*
- **Launch on Login**: Enables or disables background startup by managing `~/.config/autostart/geezkey.desktop`.

### 6. About
Displays version information (`1.2.0rc3`), application description, MIT license reference, and links to documentation and the source repository.

---

## Upgrading from 1.0.0-rc1

GeezKey 1.1.0 replaces the older direct-mapping mode with the vowel-combination typing engine.

When you launch GeezKey for the first time after upgrading:
1. **Automatic One-Time Migration**:
   - If your active layout is an older version 1 layout, GeezKey automatically backs up your configuration to `~/.config/geezkey/config.json.pre-vowel.bak`.
   - It installs the bundled v2 vowel layout as `~/.config/geezkey/layouts/vowel.json` (if not already present).
   - It sets `vowel` as your active layout and marks migration as complete.
   - **Your legacy v1 layout files remain completely intact on disk.**
2. **Engine Compatibility**:
   - The IBus engine automatically translates older v1 layout files in memory, allowing legacy layouts to continue functioning if selected.
   - The graphical editor and layout list exclusively manage modern v2 layouts. The older one-key-one-letter mode is no longer offered in the application.

---

## Restore Default vs Reset all to default

It is important to understand the difference between these two actions:
- **Restore Default** (on the **Home** page):
  Restores the factory default v2 layout into `~/.config/geezkey/layouts/default.json`. If `default.json` already exists, it is backed up to `default.json.bak`. This operation does not change which layout is currently active in `config.json`.
- **Reset all to default** (in the **Key Assignments** editor):
  Resets all key assignments in the currently edited layout back to the factory default values in memory. It does not write anything to disk until you click **Save**.

---

## Engine Hot-Reload

When you edit a layout, adjust the compose wait time, or switch the active layout, **you do not need to restart the engine or log out**.

The engine computes a fast layout signature whenever an input focus-in or engine-enable event occurs. If the configuration or layout file has changed, the engine instantly reloads the updated mappings and timeout in memory with zero per-key file access overhead.

---

## Command Line Options

- `geezkey`: Launch the graphical interface.
- `geezkey --minimized` (or `-m`): Start GeezKey in the background without presenting a window.
- `geezkey --install-vowel-layout`: Advanced option that adds the bundled vowel layout as "vowel" without opening a window.
- `geezkey --help`: View available command-line options.

---

## File Locations

- `~/.config/geezkey/config.json`: General configuration, active layout name (`current_layout`), and preferences (including `compose_timeout_ms`).
- `~/.config/geezkey/config.json.pre-vowel.bak`: Backup created automatically during migration from 1.0.0-rc1.
- `~/.config/geezkey/layouts/`: User layout JSON files (e.g., `vowel.json`, `default.json`).
- `~/.config/geezkey/layouts/default.json.bak`: Backup created when using "Restore Default".
- `~/.cache/geezkey/engine.log`: Engine activity log file (permissions `0600`).
- `~/.config/autostart/geezkey.desktop`: Autostart desktop entry (created when "Launch on Login" is enabled).

---

## Layout JSON Format (v2)

GeezKey layouts follow schema version 2. Layouts define consonant families (7 orders), direct keys, vowel lookup tables, double-press rules, and standalone vowels.

For the complete schema specification and JSON structure, see the [Layout Schema Specification](layout-schema.md).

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
- Confirm GeezKey is the active input source:
  ```bash
  ibus engine
  ```
  It should output `geezkey`.
- Check `~/.cache/geezkey/engine.log` for any engine errors.

### 3. Vowel composition feels too fast or too slow
- Open **GeezKey > Preferences**.
- Adjust the **Compose Wait Time** number box (e.g. increase toward 2000 ms if you want more time, or decrease toward 800 ms if you type rapidly).
- Click into any text field; the engine will immediately apply the new wait time.

### 4. Engine Logs & Privacy
The engine logs lifecycle events, layout reloads, and error messages to:
```bash
~/.cache/geezkey/engine.log
```
- Keystroke logging is disabled by default for privacy. No typed text is ever recorded in standard operations.
- The engine log file is readable only by the user (mode 0600) and the log directory is created private (mode 0700) when the engine creates it.
- Per-key debugging is only active when `GEEZKEY_DEBUG=1` is explicitly present in the environment of the process that launches the engine.
- If the log file exceeds 1 MB, it is automatically rotated to `engine.log.1`.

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

- **IBus only**: Requires the IBus input method framework.
- **On-Screen Keyboard**: The "On-Screen Keyboard" switch in Preferences is currently a preview setting that only stores a configuration value; no virtual on-screen keyboard is implemented yet.
- **Autostart file persistence**: Removing the package (`sudo apt remove geezkey`) removes system binaries but leaves user files intact, including `~/.config/geezkey/`, `~/.cache/geezkey/`, and `~/.config/autostart/geezkey.desktop` (which must be deleted manually if autostart was enabled).
- **Input source switching**: Switching between English and Amharic uses your desktop's input-source controls (e.g., `Super+Space` or the language indicator). GeezKey does not modify system input-switching shortcuts.
- **Layer support**: Only the `base` and `shift` layers are supported. Modifiers like `Ctrl`, `Alt`, and `Super` (Meta) immediately finish any pending letter and pass through to preserve desktop application shortcuts (except configured `Ctrl+Shift` / `Ctrl+Shift+Alt` letter shortcuts).
