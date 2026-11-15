# GeezKey Vowel-Combination Mode: Architecture & Design Document (v2)

This document specifies the architecture, state machine, layout schema version 2, Unicode family data, and implementation plan for vowel-combination typing in GeezKey.

---

## 1. Goal

Version 1.0 of GeezKey implemented direct key-to-character mapping (one key press produces one character). Version 2 replaces direct typing with **natural Amharic vowel-combination typing**:
- Pressing a consonant key enters a pending state displaying the consonant's **6th form** (*Sades*, e.g., 'ህ').
- Pressing a vowel key (`a`, `u`, `i`, `e`, `o`) within a configurable time window composes with the pending consonant to produce the matching form (1st through 7th order).
- Pressing a vowel key with no consonant pending produces the **standalone vowel family** (አ, ኡ, ኢ, ኣ, ኤ, እ, ኦ).
- Direct single-character entries are retained for non-family keys (digits, Latin punctuation, Ethiopic punctuation like `፡` and `።`).

---

## 2. Core Decisions & Rules

1. **Timing & Timeout**:
   - Configurable compose timeout stored as `compose_timeout_ms` under `"preferences"` in `~/.config/geezkey/config.json`.
   - Default: `2000` ms (2.0 seconds).
   - Valid range: `200` ms to `5000` ms.
   - The timer restarts after each accepted composing keystroke.

2. **Vowel Order Mapping (for any consonant, e.g., 'h')**:
   - `h` alone (timeout or commit) -> 6th form (`ህ`, *Sades*)
   - `h` + `a` -> 1st form (`ሀ`, *Ge'ez*)
   - `h` + `u` -> 2nd form (`ሁ`, *Ka'eb*)
   - `h` + `i` -> 3rd form (`ሂ`, *Sales*)
   - `h` + `a` + `a` (double `a`) -> 4th form (`ሃ`, *Rabe*)
   - `h` + `e` -> 5th form (`ሄ`, *Hames*)
   - `h` + `o` -> 7th form (`ሆ`, *Sabe*)

3. **Standalone Vowel Family (pressed without pending consonant)**:
   - `a` -> 1st form (`አ`)
   - `u` -> 2nd form (`ኡ`)
   - `i` -> 3rd form (`ኢ`)
   - `a` + `a` (double `a`) -> 4th form (`ኣ`)
   - `e` -> 5th form (`ኤ`)
   - `Shift+E` -> 6th form (`እ`) (direct single-character entry on Shift layer)
   - `o` -> 7th form (`ኦ`)
   - The double-press table retains only the `KEY_A` -> 4th form (`ኣ`) mapping.

4. **Multi-Press Rules for Consonants & Vowels**:
   - **Second `e` press**: Pressing `e` a second time (whether standalone `e + e` or after a consonant `h + e + e`) commits the 5th form (`ኤ` or `ሄ`) and starts a new pending standalone vowel `ኤ` (5th form).
   - **Triple `a` press (`h` + `a` + `a` + `a` or `a` + `a` + `a`)**: The first two `a`s produce the 4th form (`ሃ` or `ኣ`). The third `a` commits the 4th form and starts a new standalone pending vowel `አ` (1st form).

---

## 3. State Machine & Sequence Table

### States
- **`IDLE`**: No pending text. The engine is waiting for input.
- **`PENDING_CONSONANT`**: A consonant key has been pressed. The pending preedit displays the current form (starts at 6th form). The compose timer is active.
- **`PENDING_VOWEL`**: A standalone vowel key has been pressed without a consonant. Preedit displays the vowel form. The compose timer is active.

### State Transitions
```
                ┌───────────────────────────────────────────────┐
                │                                               │
                │                     IDLE                      │
                │                                               │
                └───┬───────────────────────┬───────────────┬───┘
                    │                       │               │
      consonant key │             vowel key │               │ direct entry / passthrough
                    ▼                       ▼               ▼
        ┌───────────────────────┐ ┌───────────────────┐ (commit directly;
        │   PENDING_CONSONANT   │ │   PENDING_VOWEL   │  remain in IDLE)
        │ (preedit: 6th form;   │ │ (preedit: vowel;  │
        │  compose timer active)│ │  timer active)    │
        └───────────┬───────────┘ └─────────┬─────────┘
                    │                       │
                    └───────────┬───────────┘
                                │
                 timeout / new consonant / space /
                 enter / tab / punct / nav / shortcuts
                                │
                                ▼
                         (commit pending;
                          return to IDLE)
```

### Table of Every Key Sequence & Result

| Starting State | Incoming Key | Action & State Transition | Output / Preedit Text | Timer |
|---|---|---|---|---|
| **IDLE** | Consonant `h` | Enter `PENDING_CONSONANT` (family H) | Preedit: `ህ` (6th form) | Starts |
| **IDLE** | Vowel `a` | Enter `PENDING_VOWEL` (standalone) | Preedit: `አ` (1st form) | Starts |
| **IDLE** | Vowel `u` | Enter `PENDING_VOWEL` (standalone) | Preedit: `ኡ` (2nd form) | Starts |
| **IDLE** | Vowel `i` | Enter `PENDING_VOWEL` (standalone) | Preedit: `ኢ` (3rd form) | Starts |
| **IDLE** | Vowel `e` | Enter `PENDING_VOWEL` (standalone) | Preedit: `ኤ` (5th form) | Starts |
| **IDLE** | Vowel `o` | Enter `PENDING_VOWEL` (standalone) | Preedit: `ኦ` (7th form) | Starts |
| **IDLE** | Direct key (e.g., `1`, `፤`, `፡`) | Commit direct character immediately; stay `IDLE` | Commit: `1`, `፤`, or `፡` | None |
| **IDLE** | Passthrough (Arrows, Home, Tab) | Pass through to application; stay `IDLE` | Passthrough | None |
| **IDLE** | Modifier combo (`Ctrl+C`, `Alt+Tab`) | Pass through untouched; stay `IDLE` | Passthrough | None |
| **PENDING_CONSONANT** (`ህ`) | Vowel `a` | Update form to 1st; stay `PENDING_CONSONANT` | Preedit: `ሀ` (1st form) | Restarts |
| **PENDING_CONSONANT** (`ህ`) | Vowel `u` | Update form to 2nd; stay `PENDING_CONSONANT` | Preedit: `ሁ` (2nd form) | Restarts |
| **PENDING_CONSONANT** (`ህ`) | Vowel `i` | Update form to 3rd; stay `PENDING_CONSONANT` | Preedit: `ሂ` (3rd form) | Restarts |
| **PENDING_CONSONANT** (`ህ`) | Vowel `e` | Update form to 5th; stay `PENDING_CONSONANT` | Preedit: `ሄ` (5th form) | Restarts |
| **PENDING_CONSONANT** (`ህ`) | Vowel `o` | Update form to 7th; stay `PENDING_CONSONANT` | Preedit: `ሆ` (7th form) | Restarts |
| **PENDING_CONSONANT** (`ሀ`) | Vowel `a` (second `a`) | Upgrade to 4th form (`double_press`); stay `PENDING` | Preedit: `ሃ` (4th form) | Restarts |
| **PENDING_CONSONANT** (`ሃ`) | Vowel `a` (third `a`) | Commit `ሃ`; start `PENDING_VOWEL` (`አ`) | Commit: `ሃ`; Preedit: `አ` | Restarts |
| **PENDING_CONSONANT** (`ሄ`) | Vowel `e` (second `e`) | Commit `ሄ`; start `PENDING_VOWEL` (`ኤ`) | Commit: `ሄ`; Preedit: `ኤ` | Restarts |
| **PENDING_CONSONANT** (`ህ`) | Another consonant `l` | Commit `ህ`; start `PENDING_CONSONANT` (L) | Commit: `ህ`; Preedit: `ል` | Restarts |
| **PENDING_CONSONANT** (`ሀ`) | Another consonant `l` | Commit `ሀ`; start `PENDING_CONSONANT` (L) | Commit: `ሀ`; Preedit: `ል` | Restarts |
| **PENDING_CONSONANT** (`ህ`) | Timeout fires | Commit `ህ`; transition to `IDLE` | Commit: `ህ` | Stops |
| **PENDING_CONSONANT** (`ህ`) | Space / Enter / Tab | Commit `ህ`; pass whitespace key; to `IDLE` | Commit: `ህ` + Space/Enter | Stops |
| **PENDING_CONSONANT** (`ህ`) | Direct punct (`;` -> `፤`, `.` -> `።`, `,` -> `፣`) | Commit `ህ`; commit direct char; to `IDLE` | Commit: `ህ፤`, `ህ።`, `ህ፣` | Stops |
| **PENDING_CONSONANT** (`ህ`) | Shift+E (`እ`) | Commit `ህ`; commit `እ`; to `IDLE` | Commit: `ህእ` | Stops |
| **PENDING_CONSONANT** (`ህ`) | Navigation (Arrow keys) | Commit `ህ`; pass navigation key; to `IDLE` | Commit: `ህ` + Arrow key | Stops |
| **PENDING_CONSONANT** (`ህ`) | Backspace | Cancel pending character; consume key; to `IDLE` | Preedit cleared (no commit)| Stops |
| **PENDING_CONSONANT** (`ህ`) | Escape | Commit `ህ`; pass Escape; to `IDLE` | Commit: `ህ` + Escape | Stops |
| **PENDING_CONSONANT** (`ህ`) | Shortcuts (`Ctrl+S`) | Commit `ህ`; pass shortcut; to `IDLE` | Commit: `ህ` + Ctrl+S | Stops |
| **PENDING_CONSONANT** (`ህ`) | Focus-Out / Disable | Commit `ህ`; to `IDLE` | Commit: `ህ` | Stops |
| **PENDING_VOWEL** (`አ`) | Vowel `a` (second `a`) | Upgrade to 4th form (`double_press`); stay `PENDING` | Preedit: `ኣ` (4th form) | Restarts |
| **PENDING_VOWEL** (`ኣ`) | Vowel `a` (third `a`) | Commit `ኣ`; start `PENDING_VOWEL` (`አ`) | Commit: `ኣ`; Preedit: `አ` | Restarts |
| **PENDING_VOWEL** (`ኤ`) | Vowel `e` (second `e`) | Commit `ኤ`; start `PENDING_VOWEL` (`ኤ`) | Commit: `ኤ`; Preedit: `ኤ` | Restarts |
| **PENDING_VOWEL** (`አ`) | Shift+E (`እ`) | Commit `አ`; commit `እ`; to `IDLE` | Commit: `አእ` | Stops |
| **IDLE** | Shift+E (`እ`) | Commit `እ` directly; stay `IDLE` | Commit: `እ` | None |
| **IDLE** | Direct punct (`.` -> `።`, `,` -> `፣`, `;` -> `፤`) | Commit direct character immediately; stay `IDLE` | Commit: `።`, `፣`, `፤` | None |
| **IDLE** | Shift direct punct (`Shift+;` -> `፡`, `Shift+/` -> `፧`) | Commit direct character immediately; stay `IDLE` | Commit: `፡`, `፧` | None |
| **IDLE** | Plain slash `/`, Shift+comma `<` | Pass through untouched; stay `IDLE` | Passthrough | None |
| **PENDING_VOWEL** (`አ`) | Another consonant `b` | Commit `አ`; start `PENDING_CONSONANT` (`ብ`) | Commit: `አ`; Preedit: `ብ` | Restarts |
| **PENDING_VOWEL** (`አ`) | Timeout fires | Commit `አ`; transition to `IDLE` | Commit: `አ` | Stops |
| **PENDING_VOWEL** (`አ`) | Space / Enter / Tab | Commit `አ`; pass whitespace key; to `IDLE` | Commit: `አ` + Space/Enter | Stops |
| **PENDING_VOWEL** (`አ`) | Backspace | Cancel pending vowel; consume key; to `IDLE` | Preedit cleared (no commit)| Stops |

---

## 4. Preedit Display & Client Capabilities

### Standard IBus Preedit
The engine displays pending characters using IBus's preedit interface:
```python
text = IBus.Text.new_from_string(pending_char)
self.update_preedit_text(text, cursor_pos=len(pending_char), visible=True)
```
When committed or cancelled:
```python
self.hide_preedit_text()
```

### Client Capability Analysis
During runtime testing on Ubuntu 26.04 (GNOME/Wayland), client capability reports show:
`cap = 9` (binary `0b1001`):
- Bit 0 (`1`): `IBUS_CAP_PREEDIT_TEXT` (client natively supports inline preedit).
- Bit 3 (`8`): `IBUS_CAP_FOCUS` (client reports focus-in and focus-out events).

### Clients Without Preedit Support
If a legacy or minimal application connects with `(cap & IBUS_CAP_PREEDIT_TEXT) == 0`:
- **Option 1 (Synthetic Backspace Simulation)**: Commit the 6th form immediately; if a vowel key arrives within timeout, send a synthetic backspace event followed by the combined character.
  *Risk*: High. Synthetic backspace causes visual flickering, corrupts undo/redo history, fails in terminal apps, and can trigger application shortcuts.
- **Option 2 (Floating Candidate Window)**: Display the pending character in an IBus floating candidate popup anchored near the cursor, committing only upon completion or timeout.
  *Risk*: Slight visual disconnect from the main cursor line.
- **Option 3 (Blind Compose)**: Buffer input silently without visual feedback until a vowel, timeout, or commit event occurs.
  *Risk*: Poor user experience; user cannot verify pending consonant.
- **Recommendation**: Recommend **Option 2 (Floating Candidate Window)** as the safest fallback when `IBUS_CAP_PREEDIT_TEXT` is missing. Standard inline preedit remains the primary mechanism for all standard GTK, Qt, browser, and desktop clients.

---

## 5. Layout Format v2 (Schema Version 2)

Layout format v2 introduces family definitions while preserving layer separation and direct entries.

### JSON Structure Specification
```json
{
  "schema_version": 2,
  "name": "Default (Amharic Vowel-Combination)",
  "description": "Default Amharic layout with vowel-combination typing for GeezKey",
  "vowels": {
    "KEY_A": 1,
    "KEY_U": 2,
    "KEY_I": 3,
    "KEY_E": 5,
    "KEY_O": 7
  },
  "double_press": {
    "KEY_A": 4
  },
  "standalone_vowels": [
    "አ", "ኡ", "ኢ", "ኣ", "ኤ", "እ", "ኦ"
  ],
  "labialized": {},
  "layers": {
    "base": {
      "KEY_H": ["ሀ", "ሁ", "ሂ", "ሃ", "ሄ", "ህ", "ሆ"],
      "KEY_L": ["ለ", "ሉ", "ሊ", "ላ", "ሌ", "ል", "ሎ"],
      "KEY_1": "1",
      "KEY_DOT": "።",
      "KEY_COMMA": "፣",
      "KEY_SEMICOLON": "፤"
    },
    "shift": {
      "KEY_H": ["ሐ", "ሑ", "ሒ", "ሓ", "ሔ", "ሕ", "ሖ"],
      "KEY_E": "እ",
      "KEY_SEMICOLON": "፡",
      "KEY_SLASH": "፧"
    }
  }
}
```

### Schema Rules
1. `schema_version`: Must be integer `2`.
2. `name`: Required string, trimmed length 1 to 64 characters, no control characters.
3. `description`: Optional string, maximum length 256 characters.
4. `vowels`: Dictionary mapping valid Linux evdev key names (`KEY_*`) to 1-based order integers in range `[1, 7]`.
5. `double_press`: Dictionary mapping vowel key names to upgraded order integers in range `[1, 7]`.
6. `standalone_vowels`: List of exactly 7 single-character strings in Unicode NFC form.
7. `labialized`: Optional object reserved for labialized ("W" series) definitions (validated, ignored for now).
8. `layers`: Must contain `"base"` and optional `"shift"`.
   - Each key must be in `ALLOWED_KEYS`.
   - Each value must be either:
     a) A single UTF-8 character string (direct entry).
     b) A list of 7 or 8 single UTF-8 character strings (consonant family, 1st to 7th order, optional 8th labialized form).
   - All characters must be in Unicode NFC form, non-space, and non-control.
9. Unknown top-level fields are rejected.

---

## 6. Labialized Syllables ("W" Series)

### Unicode Syllable Inventory
In the Unicode Ethiopic block (U+1200 to U+137F), there are **55 labialized consonant syllables** formed by combining a consonant with the medial glide /w/ (plus the 7 forms of the standalone ወ family, yielding 62 total syllables with "W" in their Unicode names).

Ten commonly used labialized syllables in everyday Amharic include:
1. `ጓ` (U+1313, ETHIOPIC SYLLABLE GWAA)
2. `ቋ` (U+124B, ETHIOPIC SYLLABLE QWAA)
3. `ኳ` (U+12B3, ETHIOPIC SYLLABLE KWAA)
4. `ሏ` (U+120F, ETHIOPIC SYLLABLE LWA)
5. `ሟ` (U+121F, ETHIOPIC SYLLABLE MWA)
6. `ሷ` (U+1237, ETHIOPIC SYLLABLE SWA)
7. `ቧ` (U+1267, ETHIOPIC SYLLABLE BWA)
8. `ቷ` (U+1277, ETHIOPIC SYLLABLE TWA)
9. `ቿ` (U+127F, ETHIOPIC SYLLABLE CWA)
10. `ዟ` (U+12DF, ETHIOPIC SYLLABLE ZWA)

### Proposal for Typing in a Later Step
Typing for labialized syllables will be addressed in a subsequent step through one of two intuitive interaction models:
1. **Consonant + `w` + Vowel (Natural Labiovelar Compose)**:
   - Pressing consonant (e.g. `g` -> `ግ`) followed by `w` transitions into `PENDING_LABIALIZED`.
   - Subsequent vowel completes the labialized order: `g + w + a` produces `ጓ`, `k + w + a` produces `ኳ`, `q + w + a` produces `ቋ`.
2. **Consonant + `w` (Direct 8th Form / -WA Suffix)**:
   - For consonants that only have an 8th form (such as `ሏ`, `ሟ`, `ሷ`, `ቧ`, `ቷ`), pressing `w` immediately selects the 8th form from the layout family array without requiring an extra vowel.

---

## 7. Migration of Version 1 Layouts

To ensure seamless backward compatibility:
- When GeezKey loads a layout with `schema_version == 1`, `convert_v1_to_v2()` transforms the dictionary in memory.
- All single-character mappings are preserved as direct entries under `layers.base` and `layers.shift`.
- Default `vowels`, `double_press`, and `standalone_vowels` structures are injected into the in-memory representation.
- **The user's layout file on disk is never overwritten or mutated during load.**

---

## 8. Security & Privacy Design

1. **Zero Text Collection**:
   - No typed text, pending composing characters, or completed syllables are ever recorded, saved, or transmitted.
2. **Debug Mode Isolation**:
   - In accordance with Step 17 security standards, per-key logging is disabled by default. Keypress and composition diagnostics run **only** when `GEEZKEY_DEBUG=1` is set in the engine environment.
3. **Pure JSON Validation**:
   - Layout files contain only static strings and arrays. No executable expressions or scripts are parsed. Imports enforce a 1 MB file size limit.

---

## 9. Test Plan

1. **Schema Validation Tests**:
   - Verify valid v2 layout acceptance.
   - Reject invalid family lengths (not in 7 or 8 forms).
   - Reject empty strings, whitespace, and control characters within families.
   - Reject invalid key names or unknown top-level keys.
   - Reject invalid vowel order values (< 1 or > 7).
   - Verify optional `labialized` top-level section acceptance.
2. **Backward Compatibility Tests**:
   - Load and validate legacy v1 layouts.
   - Verify in-memory conversion to v2 structure with original mappings intact.
   - Confirm layout file on disk is never altered on load.
3. **Unicode Family Generator Tests**:
   - Verify all 37 families are built purely from code point math.
   - Verify `unicodedata.name` conformity for all 7 orders.
   - Ensure zero duplicate forms within base and shift layers.
4. **Environment Isolation**:
   - All validation and conversion modules must execute with standard library only (no `gi`, `Gtk`, or `IBus` dependencies).

---

## 10. Open Questions & Review Items

1. **User Review of Default Consonant Mapping**:
   - Does the proposed assignment for `x` -> ሸ (SHA) and `Shift+S` -> ሠ (SZA) match user typing preferences, or would the user prefer `x` -> ኀ and `Shift+S` -> ሸ?
   - Is `Shift+A` for the ዐ (Ayin / Pharyngeal A) family intuitive?
2. **Labiovelar Series (Diptongs)**:
   - Ethiopic includes labiovelar combinations (e.g., ቋ, ኋ, ኳ, ጓ) typically typed as consonant + `w` + vowel or consonant + `u` + `a`. How should these be structured in layout schema v3?
3. **Double-press Timing Window**:
   - Should the window for a second vowel press (e.g. `a` then `a` for 4th form) use the same `compose_timeout_ms` as the consonant-to-vowel compose window, or a shorter double-click style window? (Default recommendation: use `compose_timeout_ms`).
