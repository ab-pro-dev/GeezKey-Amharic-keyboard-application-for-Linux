# GeezKey Layout File Specification (Schema Version 2)

## Overview
GeezKey layout files are UTF-8 encoded JSON documents defining keyboard layer mappings, consonant families, direct single-character keys, vowel lookup tables, and standalone vowels.

The root structure must be a single JSON object with `schema_version` equal to `2`.

---

## Format Example

Below is an excerpt from the bundled default layout (`default_layout_v2.json`):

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
      "KEY_M": ["መ", "ሙ", "ሚ", "ማ", "ሜ", "ም", "ሞ"],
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

---

## Top-Level Schema

| Field | Type | Required | Description / Constraints |
|:---|:---|:---|:---|
| `schema_version` | integer | Yes | Must be integer `2`. Files with `schema_version: 1` are legacy layouts translated in memory. |
| `name` | string | Yes | 1–64 characters after trimming whitespace. No control characters. |
| `description` | string | No | Optional human-readable description. Maximum 256 characters. |
| `vowels` | object | Yes | Mapping of Linux evdev key names (`KEY_*`) to 1-based order integers in range `[1, 7]`. |
| `double_press` | object | Yes | Mapping of vowel key names to upgraded order integers in range `[1, 7]`. Default: `{"KEY_A": 4}`. |
| `standalone_vowels` | array | Yes | List of exactly 7 single UTF-8 characters representing standalone vowel forms `[1st, 2nd, 3rd, 4th, 5th, 6th, 7th]` order (`["አ", "ኡ", "ኢ", "ኣ", "ኤ", "እ", "ኦ"]`). |
| `typing_rules` | object | No | Maps 1–8 case-sensitive US keyboard symbols to one character. The unshifted break key and spaces are reserved. |
| `chords` | object | No | Legacy bindings are validated and preserved for import and export. The engine ignores them. |
| `labialized` | object | No | Reserved dictionary for future labialized ("W" series) definitions. Validated if present. |
| `layers` | object | Yes | Container object defining `"base"` and optional `"shift"` layer mappings. |

---

## Vowel Lookup Tables

### `vowels`
Defines which physical keys function as vowels and which order they select:
- `"KEY_A": 1` -> 1st order (*Ge'ez*)
- `"KEY_U": 2` -> 2nd order (*Ka'eb*)
- `"KEY_I": 3` -> 3rd order (*Sales*)
- `"KEY_E": 5` -> 5th order (*Hames*)
- `"KEY_O": 7` -> 7th order (*Sabe*)

### `double_press`
Defines which order is selected when a vowel key is pressed a second time within the wait time window:
- `"KEY_A": 4` -> 4th order (*Rabe*). For example, `h` + `a` produces `ሀ` (1st form); pressing `a` again produces `ሃ` (4th form).

### `standalone_vowels`
A list of 7 single-character strings used when vowel keys are typed without a preceding consonant:
1. `አ` (1st order, `a`)
2. `ኡ` (2nd order, `u`)
3. `ኢ` (3rd order, `i`)
4. `ኣ` (4th order, `a` + `a`)
5. `ኤ` (5th order, `e`)
6. `እ` (6th order, `Shift+E`)
7. `ኦ` (7th order, `o`)

---

## Layers Specification

The `layers` object contains:
- `base`: Mapping applied when no modifier key is active.
- `shift`: Optional mapping applied when the Shift key is held.

Each key within a layer must be a valid Linux evdev key name from the allowed key set (e.g., `KEY_A` through `KEY_Z`, `KEY_0` through `KEY_9`, punctuation keys).

### Allowed Entry Values:
1. **Consonant Family (List of Strings)**:
   - A JSON array containing exactly **7 single UTF-8 characters** representing forms 1 through 7 (`[1st, 2nd, 3rd, 4th, 5th, 6th, 7th]` orders).
   - The optional eighth character overrides the inferred `ua` form for this family.
   - Example: `"KEY_H": ["ሀ", "ሁ", "ሂ", "ሃ", "ሄ", "ህ", "ሆ"]`
2. **Direct Entry (Single Character String)**:
   - A single Unicode code point string (length 1).
   - Used for digits, Latin punctuation, and direct Ethiopic characters.
   - Examples: `"KEY_1": "1"`, `"KEY_DOT": "።"`, `"KEY_SEMICOLON": "፤"`, `"KEY_E": "እ"` (on Shift layer).

---

## Key Names (Linux evdev)

Allowed key names are restricted to standard Linux evdev identifiers:
- Letters: `KEY_A` through `KEY_Z`
- Digits: `KEY_0` through `KEY_9`
- Punctuation & Symbols:
  - `KEY_MINUS`, `KEY_EQUAL`
  - `KEY_LEFTBRACE`, `KEY_RIGHTBRACE`
  - `KEY_BACKSLASH`
  - `KEY_SEMICOLON`, `KEY_APOSTROPHE`
  - `KEY_GRAVE`
  - `KEY_COMMA`, `KEY_DOT`, `KEY_SLASH`
  - `KEY_SPACE`

### Non-Mappable Keys
The following keys are **never** mappable in layout files and pass through to the underlying application:
- Modifiers: `Shift`, `Ctrl`, `Alt`, `Meta`/`Super`, `CapsLock`
- Navigation & Editing: `Enter`, `Backspace`, `Tab`, `Esc`, arrow keys (`Up`, `Down`, `Left`, `Right`), `Home`, `End`, `PageUp`, `PageDown`, `Insert`, `Delete`

---

## Validation & Constraints

1. **Character Validation**:
   - All characters must be in Unicode Normalization Form C (NFC).
   - Control characters, surrogates, and whitespace are rejected.
2. **Duplicate Detection**:
   - Assigning the same consonant family or character to multiple keys produces a non-blocking **warning**, not a fatal error.
3. **File Size Limit**:
   - Files larger than 1 MB (1,048,576 bytes) are rejected before parsing to prevent denial-of-service attacks.
4. **Safe Parsing**:
   - Files are parsed strictly as standard JSON with `json.load()`. No code or expressions are ever evaluated.

---

## Backward Compatibility with Schema Version 1

GeezKey retains full backward compatibility for older layout files:
- When a layout with `schema_version: 1` is encountered, the engine calls `convert_v1_to_v2()` in memory.
- Existing single-character mappings are retained as direct entries under `layers.base` and `layers.shift`.
- Standard default vowel tables and standalone vowel definitions are added in memory.
- The layout file on disk is never modified.
