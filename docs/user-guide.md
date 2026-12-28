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
Choose **Keys**, **Typing rules**, **Vowels**, or **Consonants** at the top. In a narrow window, use the dropdown. You can switch sections without losing edits. The bottom bar appears when you make a change. **Save** (Ctrl+S) writes all edits for this layout. **Discard** undoes all unsaved changes across the four sections.

#### Keys

Choose **Normal** or **Shift**, then select a key. Click a form below the keyboard to replace one character, or use **Change family** to replace the whole family. You can also assign a family or a single character to an empty key. **Clear key** removes the assignment. **Reset key** restores the default for that layer. The menu beside the layer controls can reset the entire layout.

#### Vowels

Select a vowel on the keyboard to jump to its form. Under **After a consonant**, choose a row and type one to three keys. For example, the ending in form 5 is normally `ee`. Form 6 uses the consonant alone. If another form uses your sequence, review the proposed swap before confirming.

Choose **Standalone vowels** or **Shift vowels** to customize vowels typed on their own. Use **Add vowels** if the table is missing, or **Change family** to replace its letters. **Reset vowels** restores all three tables and clears Normal assignments on default vowel keys.

#### Consonants

Use **Add sequence** to map two or three keys to a letter family. Choose a row to edit it. The **Break key** separates letters that would otherwise combine.

#### Typing rules

For ቧ type `bua`, for ሏ type `lua`, and for ጧ type `Tua` (Shift only on T).
Use **Add rule** to give a character another spelling, such as `bwa` for ቧ.
Save with **Ctrl+S**. These rules are specific to the selected layout.
The old Ctrl+Shift letter combinations now pass through to your applications.

### 4. Preferences

- **Switching between English and Amharic** — Use the desktop input menu or its shortcut, commonly **Super+Space**. Select **Open Keyboard Settings** to check your desktop’s bindings if this button is available.
- **Theme**: Select between **System**, **Light**, and **Dark** themes. The color scheme updates live across the application and persists to `config.json`.
- **Compose Wait Time**: Adjust the wait time window for vowel composition (range: 200 ms to 5000 ms, default: 1500 ms). Changes are saved to `config.json` and apply automatically when you click into any text field.
- **Launch on Login**: Enables or disables background startup by managing `~/.config/autostart/geezkey.desktop`.

### 5. About
Displays version information, application description, MIT license reference, and links to documentation and the source repository.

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

## Linux compatibility

See the [installation guide](installation.md#tested-environments) for desktop
test results and a short typing test. If input switching fails, run
`geezkey --diagnose` from a terminal in your desktop session.

## Known Limitations

- **IBus only**: Requires the IBus input method framework.
- **On-screen keyboard** is unavailable.
- **Autostart file persistence**: Removing the package removes system binaries but leaves user files intact, including `~/.config/geezkey/`, `~/.cache/geezkey/`, and `~/.config/autostart/geezkey.desktop` (which must be deleted manually if autostart was enabled).
- **Input source switching** — Use your desktop’s input menu or switching shortcut (often `Super+Space`). **Preferences → Switching between English and Amharic** links to your keyboard settings when available.
- **Layer support** — The Normal and Shift layers handle typing. GeezKey passes Ctrl, Alt and Super combinations through to your applications after committing any pending syllable.
