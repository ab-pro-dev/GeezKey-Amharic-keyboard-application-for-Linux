# GeezKey Layout File Specification (v1)

## Overview
GeezKey layout files are UTF-8 encoded JSON documents defining key-to-character mappings across input layers. The root structure must be a single JSON object.

## Format Example
```json
{
  "schema_version": 1,
  "name": "Default",
  "description": "optional text",
  "layers": {
    "base": {
      "KEY_A": "ሀ"
    },
    "shift": {}
  }
}
```

## Top-Level Schema

| Field | Type | Required | Description / Constraints |
| :--- | :--- | :--- | :--- |
| `schema_version` | integer | Yes | Must be exactly `1`. Any other value is rejected. |
| `name` | string | Yes | 1–64 characters after trimming whitespace. No control characters. |
| `description` | string | No | Optional human-readable description. Max 256 characters. |
| `layers` | object | Yes | Container for layer mappings. Only `"base"` and `"shift"` keys allowed. |

- **Strict Validation**: Unknown top-level keys are rejected in v1.

## Layers Specification

| Layer | Type | Status | Description |
| :--- | :--- | :--- | :--- |
| `base` | object | Optional | Mappings applied when no modifiers are active. Missing layer implies no assignments. |
| `shift` | object | Optional | Mappings applied when Shift modifier is active. Missing layer implies no assignments. |

- Any layer name other than `"base"` or `"shift"` is rejected.

## Key Names (Linux evdev)
Allowed keys for v1 mappings are strictly restricted to the following Linux evdev names:
- Letters: `KEY_A` through `KEY_Z`
- Digits: `KEY_0` through `KEY_9`
- Punctuation / Symbols:
  - `KEY_MINUS`, `KEY_EQUAL`
  - `KEY_LEFTBRACE`, `KEY_RIGHTBRACE`
  - `KEY_BACKSLASH`
  - `KEY_SEMICOLON`, `KEY_APOSTROPHE`
  - `KEY_GRAVE`
  - `KEY_COMMA`, `KEY_DOT`, `KEY_SLASH`
  - `KEY_SPACE`

### Non-Mappable Keys
The following keys are **NEVER** mappable and must always pass through untouched:
- Modifiers: `Shift`, `Ctrl`, `Alt`, `Meta`/`Super`, `CapsLock`
- Navigation & Editing: `Enter`, `Backspace`, `Tab`, `Esc`, arrow keys (`Up`, `Down`, `Left`, `Right`), `Home`, `End`, `PageUp`, `PageDown`, `Insert`, `Delete`

## Mapping Values
- **Length**: Exactly one Unicode code point (string of length 1). Multi-character values are rejected in v1.
- **Normalization**: Stored in Unicode Normalization Form C (NFC).
- **Disallowed**: Control characters, Unicode surrogates, and whitespace-only strings (except mappings from `KEY_SPACE`).

## Validation & Warnings
- **Duplicate Characters**: Mapping the identical output character to multiple keys within the same layer is treated as a **WARNING**, not a fatal error.
- **Reporting**: Validation warnings are returned separately from validation errors so callers can display diagnostics without failing load operations.

## Security & Parsing Constraints
- **File Size Limit**: Files larger than 1 MB (1,048,576 bytes) must be rejected prior to parsing to guard against denial-of-service from untrusted imports.
- **Safe Parsing**: Files are parsed strictly as standard JSON. Files must never be evaluated, executed, or imported as code.

## Runtime Modifier Handling
- If `Ctrl`, `Alt`, or `Meta`/`Super` is held down, the engine passes the key through untouched to the underlying application, regardless of layout configuration.

## Open Questions
- **IBus keycode-to-evdev translation on Wayland**: Translation between IBus key values/keycodes and Linux evdev key symbols must be empirically verified on Wayland during Phase 3; do not assume behavior matches X11 or matches raw scancodes.
