# GeezKey IBus Spike Test Guide

## Purpose
This guide provides copy-paste commands to run `scripts/ibus_spike.py` in the foreground and observe raw IBus key events (`keyval`, `keycode`, `state`, modifier masks) on Wayland/GNOME.

> [!NOTE]
> The spike engine always returns `False` from `do_process_key_event`, allowing all keystrokes to pass through to applications normally without interfering with standard input.

---

## Step 1: Start the Spike Engine (Terminal 1)

Open a dedicated terminal and start the spike process in the foreground:

```bash
cd ~/Documents/GeezKey
source .venv/bin/activate
python scripts/ibus_spike.py
```

Expected startup output:
```text
GeezKey spike engine running. Press Ctrl+C to stop.
```

Keep this terminal visible so you can see live event logs as you type.

---

## Step 2: Switch the Active IBus Engine (Terminal 2)

In a second terminal, command IBus to switch the active engine to `geezkeyspike` for this session:

```bash
ibus engine geezkeyspike
```

Verify that the active engine has switched:
```bash
ibus engine
```
*(Should output `geezkeyspike`)*

---

## Step 3: Test Key Events in a Text Field

1. Open any text field (e.g. a text editor like `gedit`, or a text box in your browser/terminal).
2. Press the following test keys and combinations:
   - Plain lowercase letters: `a`, `s`, `d`, `f`
   - Shift + letter: `Shift+A`, `Shift+S`
   - Control + letter: `Ctrl+C`, `Ctrl+Z`
   - Whitespace & Editing: `Space`, `Enter`, `Backspace`, `Tab`
3. Check **Terminal 1** for output lines similar to:
   ```text
   [PRESS] keyval=97 (a) keycode=38 state=0 (modifiers: none)
   [RELEASE] keyval=97 (a) keycode=38 state=0 (modifiers: RELEASE)
   [PRESS] keyval=65 (A) keycode=38 state=1 (modifiers: SHIFT)
   ```

---

## Step 4: Restore Normal Settings

When testing is complete:

1. Stop the spike engine in **Terminal 1** by pressing `Ctrl+C`.
2. In **Terminal 2**, switch IBus back to the default system keyboard layout (e.g. English US):
   ```bash
   ibus engine xkb:us::eng
   ```
   Or restart the daemon:
   ```bash
   ibus restart
   ```
