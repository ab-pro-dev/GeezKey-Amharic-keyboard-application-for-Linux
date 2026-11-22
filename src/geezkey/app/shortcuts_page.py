"""Shortcuts page for managing desktop input-source switching shortcuts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import gi

gi.require_version("Gtk", "4.0")
try:
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    HAS_ADW = True
except (ValueError, ImportError):
    HAS_ADW = False

from gi.repository import GLib, Gtk

from geezkey.core.config_manager import ConfigManager
from geezkey.core.labialized import effective_chords, format_chord_display
from geezkey.core.layout_manager import get_active_layout
from geezkey.services.shortcut_service import (
    backup_current_binding,
    detect_conflict,
    get_current_bindings,
    normalize_accelerator,
    normalize_binding,
    restore_binding,
    set_binding,
)

TARGET_SCHEMA = "org.gnome.desktop.wm.keybindings"
TARGET_KEY = "switch-input-source"
DEFAULT_IBUS_TRIGGER = "['<Super>space']"


def format_confirmation_message(
    schema: str, key: str, proposed_value: str, conflicts: list[str]
) -> str:
    """Format human-readable confirmation text for shortcut modification."""
    msg = (
        f"You are about to change the desktop input switching shortcut:\n\n"
        f"• Setting: {schema} {key}\n"
        f"• New Value: {proposed_value}\n"
    )
    if conflicts:
        msg += "\n⚠️ Potential Conflicts Detected:\n"
        for conflict in conflicts:
            msg += f"  - {conflict}\n"
        msg += "\nApplying this change may interfere with existing shortcut triggers."
    else:
        msg += "\n✓ No known shortcut conflicts detected."

    msg += "\n\nWould you like to apply this shortcut?"
    return msg


def can_apply_shortcut(proposed: str, current_bindings_list: list[str]) -> bool:
    """Check if proposed shortcut is non-empty and differs from current."""
    cleaned = proposed.strip()
    if not cleaned:
        return False

    ok, canonical_or_err = normalize_accelerator(cleaned)
    if not ok:
        return False

    proposed_norm = normalize_binding(canonical_or_err)
    for existing in current_bindings_list:
        if normalize_binding(existing) == proposed_norm:
            return False

    return True


def load_shortcut_backup(
    config_manager: ConfigManager, schema: str, key: str
) -> str | None:
    """Read backed up shortcut value from config.json."""
    if not config_manager.config_file.is_file():
        return None

    try:
        with open(config_manager.config_file, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, dict):
                backups = data.get("shortcuts_backup", {})
                if isinstance(backups, dict):
                    val = backups.get(f"{schema} {key}")
                    if isinstance(val, str):
                        return val
    except Exception:
        pass
    return None


def save_shortcut_backup(
    config_manager: ConfigManager, schema: str, key: str, value: str
) -> None:
    """Store backed up shortcut value in config.json."""
    config_manager.ensure_initialized()
    data: dict[str, Any] = {}
    if config_manager.config_file.is_file():
        try:
            with open(config_manager.config_file, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    data = loaded
        except Exception:
            data = {}

    backups = data.setdefault("shortcuts_backup", {})
    if not isinstance(backups, dict):
        data["shortcuts_backup"] = {}
        backups = data["shortcuts_backup"]

    backups[f"{schema} {key}"] = value

    try:
        from geezkey.core.config_manager import write_private_json
        write_private_json(config_manager.config_file, data, dir=config_manager.config_dir)
    except Exception:
        pass


def clear_shortcut_backup(
    config_manager: ConfigManager, schema: str, key: str
) -> None:
    """Remove a backed-up shortcut from config.json."""
    if not config_manager.config_file.is_file():
        return
    try:
        with open(config_manager.config_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            backups = data.get("shortcuts_backup")
            if isinstance(backups, dict):
                backup_key = f"{schema} {key}"
                if backup_key in backups:
                    del backups[backup_key]
                    from geezkey.core.config_manager import write_private_json
                    write_private_json(config_manager.config_file, data, dir=config_manager.config_dir)
    except Exception:
        pass


def apply_shortcut(
    config_manager: ConfigManager,
    proposed_text: str,
    schema: str = TARGET_SCHEMA,
    key: str = TARGET_KEY,
) -> tuple[bool, str]:
    """Validate, canonicalize, back up (first time only), and set shortcut.

    Never raises; returns (success, error_or_canonical).
    """
    ok, canonical_or_err = normalize_accelerator(proposed_text)
    if not ok:
        return False, canonical_or_err

    canonical = canonical_or_err
    formatted_val = f"['{canonical}']"

    # Backup current value ONLY if no backup exists yet
    existing_backup = load_shortcut_backup(config_manager, schema, key)
    if existing_backup is None:
        current_raw = backup_current_binding(schema, key)
        save_shortcut_backup(config_manager, schema, key, current_raw)

    set_ok, err = set_binding(schema, key, formatted_val)
    if not set_ok:
        return False, err
    return True, canonical


def restore_shortcut_default(
    config_manager: ConfigManager,
    schema: str = TARGET_SCHEMA,
    key: str = TARGET_KEY,
) -> tuple[bool, str]:
    """Restore backed up shortcut and clear the backup from config.

    If no backup exists, returns (False, "Nothing to restore") without modifying anything.
    """
    backup_val = load_shortcut_backup(config_manager, schema, key)
    if backup_val is None:
        return False, "Nothing to restore"

    restore_val = backup_val
    if not restore_val.strip() or restore_val.strip() in ("[]", "@as []"):
        restore_val = "@as []"

    ok, err = restore_binding(schema, key, restore_val)
    if ok:
        clear_shortcut_backup(config_manager, schema, key)
        return True, "Restored original shortcut"
    return False, err


def build_labialized_flow(config_manager: ConfigManager) -> Gtk.FlowBox:
    """Build a wrapping FlowBox displaying labialized letter shortcuts."""
    flow = Gtk.FlowBox()
    flow.set_selection_mode(Gtk.SelectionMode.NONE)
    flow.set_max_children_per_line(100)
    flow.set_min_children_per_line(1)
    flow.set_column_spacing(8)
    flow.set_row_spacing(8)
    flow.set_homogeneous(True)

    try:
        active_name = get_active_layout(config_manager)
        layout, _ = config_manager.load_layout(active_name)
    except Exception:
        layout = None

    chords = effective_chords(layout)

    def chord_sort_key(item: tuple[str, str]) -> tuple[int, str]:
        k, _ = item
        layer = 1 if "alt" in k else 0
        return (layer, k.split("+")[-1])

    for chord_key, char in sorted(chords.items(), key=chord_sort_key):
        card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        card.add_css_class("card")
        card.add_css_class("chord-card")
        card.set_margin_start(2)
        card.set_margin_end(2)
        card.set_margin_top(2)
        card.set_margin_bottom(2)

        lbl_combo = Gtk.Label(label=format_chord_display(chord_key))
        lbl_combo.set_halign(Gtk.Align.START)
        lbl_combo.set_margin_start(8)
        lbl_combo.set_margin_top(4)
        lbl_combo.set_margin_bottom(4)

        lbl_char = Gtk.Label(label=char)
        lbl_char.add_css_class("ethiopic")
        lbl_char.set_halign(Gtk.Align.END)
        lbl_char.set_hexpand(True)
        lbl_char.set_margin_end(8)
        lbl_char.set_margin_top(4)
        lbl_char.set_margin_bottom(4)

        card.append(lbl_combo)
        card.append(lbl_char)
        flow.append(card)

    return flow


if HAS_ADW:

    class ShortcutsPage(Adw.PreferencesPage):
        """Shortcuts management page using Libadwaita."""

        def __init__(self, config_manager: ConfigManager, **kwargs: Any) -> None:
            super().__init__(**kwargs)
            self.set_title("Shortcuts")
            self.config_manager = config_manager
            self._build_ui()

        def _build_ui(self) -> None:
            current_bindings = get_current_bindings()
            gnome_switch = current_bindings.get(
                (TARGET_SCHEMA, TARGET_KEY), []
            )
            ibus_triggers = current_bindings.get(
                ("org.freedesktop.ibus.general.hotkey", "trigger"), []
            )

            # 1. Current Bindings Group
            current_group = Adw.PreferencesGroup(
                title="Current System Bindings",
                description="Input source switching shortcuts currently active",
            )

            self.row_gnome = Adw.ActionRow(
                title="GNOME Switch Input Source",
                subtitle=GLib.markup_escape_text(", ".join(gnome_switch) or "(none)"),
            )
            self.row_gnome.set_use_markup(False)
            current_group.add(self.row_gnome)

            self.row_ibus = Adw.ActionRow(
                title="IBus Hotkey Triggers",
                subtitle=GLib.markup_escape_text(", ".join(ibus_triggers) or "(none)"),
            )
            self.row_ibus.set_use_markup(False)
            current_group.add(self.row_ibus)
            self.add(current_group)

            # 2. Configure Shortcut Group
            config_group = Adw.PreferencesGroup(
                title="Configure Input Switching Shortcut",
                description="Set the global keyboard shortcut to toggle GeezKey",
            )

            # Entry row
            self.entry_row = Adw.EntryRow()
            self.entry_row.set_use_markup(False)
            self.entry_row.set_title("Proposed Shortcut (e.g. <Control>space)")
            self.entry_row.set_text("<Control>space")
            self.entry_row.connect("changed", self._on_entry_changed)
            config_group.add(self.entry_row)

            # Conflict warning row
            self.conflict_row = Adw.ActionRow(
                title="Conflict Status",
                subtitle="Checking...",
            )
            self.conflict_row.set_use_markup(False)
            config_group.add(self.conflict_row)

            # Buttons row
            buttons_box = Gtk.Box(
                orientation=Gtk.Orientation.HORIZONTAL,
                spacing=12,
                halign=Gtk.Align.END,
                margin_top=12,
                margin_bottom=8,
            )

            self.btn_restore = Gtk.Button(label="Restore Default")
            self.btn_restore.connect("clicked", self._on_restore_clicked)
            buttons_box.append(self.btn_restore)

            self.btn_apply = Gtk.Button(label="Apply Shortcut")
            self.btn_apply.add_css_class("suggested-action")
            self.btn_apply.connect("clicked", self._on_apply_clicked)
            buttons_box.append(self.btn_apply)

            config_group.add(buttons_box)
            self.add(config_group)

            # 3. Labialized Letters Group
            lab_group = Adw.PreferencesGroup(
                title="Labialized letters",
                description="Works while GeezKey Amharic input is on.",
            )
            self.labialized_flow = build_labialized_flow(self.config_manager)
            lab_group.add(self.labialized_flow)
            self.add(lab_group)

            # Initial conflict check
            self._check_conflicts()

        def _on_entry_changed(self, _entry: Any) -> None:
            self._check_conflicts()

        def _check_conflicts(self) -> None:
            proposed = self.entry_row.get_text().strip()
            if not proposed:
                self.btn_apply.set_sensitive(False)
                self.conflict_row.set_subtitle("Enter a shortcut to test for conflicts.")
                return

            ok, canonical_or_err = normalize_accelerator(proposed)
            if not ok:
                self.btn_apply.set_sensitive(False)
                self.conflict_row.set_subtitle(f"⚠️ {canonical_or_err}")
                return

            canonical = canonical_or_err
            current_bindings = get_current_bindings()
            gnome_switch = current_bindings.get((TARGET_SCHEMA, TARGET_KEY), [])

            can_apply = can_apply_shortcut(canonical, gnome_switch)
            self.btn_apply.set_sensitive(can_apply)

            conflicts = detect_conflict(canonical, current_bindings)
            if conflicts:
                self.conflict_row.set_subtitle(f"⚠️ {'; '.join(conflicts)}")
            else:
                self.conflict_row.set_subtitle("✓ No conflicts detected.")

        def _on_apply_clicked(self, _btn: Gtk.Button) -> None:
            proposed = self.entry_row.get_text().strip()
            if not proposed:
                return

            ok, canonical_or_err = normalize_accelerator(proposed)
            if not ok:
                self.conflict_row.set_subtitle(f"⚠️ {canonical_or_err}")
                return

            canonical = canonical_or_err
            current_bindings = get_current_bindings()
            conflicts = detect_conflict(canonical, current_bindings)
            formatted_val = f"['{canonical}']"
            msg = format_confirmation_message(
                TARGET_SCHEMA, TARGET_KEY, formatted_val, conflicts
            )

            # Show explicit confirmation dialog
            parent = self.get_root()
            if hasattr(Adw, "AlertDialog"):
                dialog = Adw.AlertDialog(
                    heading="Confirm Shortcut Change",
                    body=msg,
                )
                dialog.add_response("cancel", "Cancel")
                dialog.add_response("apply", "Apply")
                dialog.set_response_appearance("apply", Adw.ResponseAppearance.SUGGESTED)
                dialog.set_default_response("cancel")
                dialog.set_close_response("cancel")

                def on_dialog_response(_d: Any, response: str) -> None:
                    if response == "apply":
                        self._apply_shortcut(proposed)

                dialog.connect("response", on_dialog_response)
                dialog.present(parent)
            elif hasattr(Gtk, "AlertDialog"):
                alert = Gtk.AlertDialog(
                    message="Confirm Shortcut Change",
                    detail=msg,
                    buttons=["Cancel", "Apply"],
                    cancel_button=0,
                    default_button=1,
                )

                def on_alert_finish(_a: Any, res: Any) -> None:
                    try:
                        if alert.choose_finish(res) == 1:
                            self._apply_shortcut(proposed)
                    except Exception:
                        pass

                alert.choose(parent, None, on_alert_finish)

        def _apply_shortcut(self, proposed: str) -> None:
            ok, msg = apply_shortcut(self.config_manager, proposed, TARGET_SCHEMA, TARGET_KEY)
            self._refresh_display()
            if not ok:
                self.conflict_row.set_subtitle(f"Error applying shortcut: {msg}")

        def _on_restore_clicked(self, _btn: Gtk.Button) -> None:
            ok, msg = restore_shortcut_default(self.config_manager, TARGET_SCHEMA, TARGET_KEY)
            if ok:
                self._refresh_display()
                self.conflict_row.set_subtitle("✓ Restored original shortcut")
            else:
                self.conflict_row.set_subtitle(msg)

        def _refresh_display(self) -> None:
            current_bindings = get_current_bindings()
            gnome_switch = current_bindings.get((TARGET_SCHEMA, TARGET_KEY), [])
            ibus_triggers = current_bindings.get(
                ("org.freedesktop.ibus.general.hotkey", "trigger"), []
            )

            self.row_gnome.set_subtitle(GLib.markup_escape_text(", ".join(gnome_switch) or "(none)"))
            self.row_ibus.set_subtitle(GLib.markup_escape_text(", ".join(ibus_triggers) or "(none)"))
            self._check_conflicts()

else:

    class ShortcutsPage(Gtk.Box):
        """Shortcuts management page fallback for plain GTK 4."""

        def __init__(self, config_manager: ConfigManager, **kwargs: Any) -> None:
            super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=16, **kwargs)
            self.set_margin_top(20)
            self.set_margin_bottom(20)
            self.set_margin_start(20)
            self.set_margin_end(20)

            self.config_manager = config_manager
            self._build_ui()

        def _build_ui(self) -> None:
            title = Gtk.Label(label="Shortcuts", halign=Gtk.Align.START)
            title.add_css_class("title-2")
            self.append(title)

            current_bindings = get_current_bindings()
            gnome_switch = current_bindings.get((TARGET_SCHEMA, TARGET_KEY), [])
            ibus_triggers = current_bindings.get(
                ("org.freedesktop.ibus.general.hotkey", "trigger"), []
            )

            self.lbl_gnome = Gtk.Label(
                label=f"GNOME Switch Input: {', '.join(gnome_switch) or '(none)'}",
                halign=Gtk.Align.START,
            )
            self.append(self.lbl_gnome)

            self.lbl_ibus = Gtk.Label(
                label=f"IBus Hotkey Triggers: {', '.join(ibus_triggers) or '(none)'}",
                halign=Gtk.Align.START,
            )
            self.append(self.lbl_ibus)

            # Entry
            entry_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            entry_box.append(Gtk.Label(label="Proposed Shortcut:"))
            self.entry_shortcut = Gtk.Entry()
            self.entry_shortcut.set_text("<Control>space")
            self.entry_shortcut.connect("changed", lambda _: self._check_conflicts())
            entry_box.append(self.entry_shortcut)
            self.append(entry_box)

            # Conflict label
            self.lbl_conflict = Gtk.Label(label="", halign=Gtk.Align.START)
            self.append(self.lbl_conflict)

            # Buttons
            btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            self.btn_apply = Gtk.Button(label="Apply Shortcut")
            self.btn_apply.connect("clicked", lambda _: self._on_apply_clicked())
            btn_box.append(self.btn_apply)

            self.btn_restore = Gtk.Button(label="Restore Default")
            self.btn_restore.connect("clicked", lambda _: self._on_restore_clicked())
            btn_box.append(self.btn_restore)
            self.append(btn_box)

            # Labialized letters section
            lab_title = Gtk.Label(label="Labialized letters", halign=Gtk.Align.START)
            lab_title.add_css_class("title-3")
            self.append(lab_title)

            lab_note = Gtk.Label(label="Works while GeezKey Amharic input is on.", halign=Gtk.Align.START)
            lab_note.add_css_class("dim-label")
            self.append(lab_note)

            self.labialized_flow = build_labialized_flow(self.config_manager)
            self.append(self.labialized_flow)

            self._check_conflicts()

        def _check_conflicts(self) -> None:
            proposed = self.entry_shortcut.get_text().strip()
            if not proposed:
                self.btn_apply.set_sensitive(False)
                self.lbl_conflict.set_text("Enter a shortcut to test.")
                return

            ok, canonical_or_err = normalize_accelerator(proposed)
            if not ok:
                self.btn_apply.set_sensitive(False)
                self.lbl_conflict.set_text(f"⚠️ {canonical_or_err}")
                return

            canonical = canonical_or_err
            current_bindings = get_current_bindings()
            gnome_switch = current_bindings.get((TARGET_SCHEMA, TARGET_KEY), [])
            self.btn_apply.set_sensitive(can_apply_shortcut(canonical, gnome_switch))

            conflicts = detect_conflict(canonical, current_bindings)
            if conflicts:
                self.lbl_conflict.set_text(f"⚠️ {'; '.join(conflicts)}")
            else:
                self.lbl_conflict.set_text("✓ No conflicts detected.")

        def _on_apply_clicked(self) -> None:
            proposed = self.entry_shortcut.get_text().strip()
            if not proposed:
                return

            ok, msg = apply_shortcut(self.config_manager, proposed, TARGET_SCHEMA, TARGET_KEY)
            self._refresh_display()
            if not ok:
                self.lbl_conflict.set_text(f"Error applying shortcut: {msg}")

        def _on_restore_clicked(self) -> None:
            ok, msg = restore_shortcut_default(self.config_manager, TARGET_SCHEMA, TARGET_KEY)
            if ok:
                self._refresh_display()
                self.lbl_conflict.set_text("✓ Restored original shortcut")
            else:
                self.lbl_conflict.set_text(msg)

        def _refresh_display(self) -> None:
            current_bindings = get_current_bindings()
            gnome_switch = current_bindings.get((TARGET_SCHEMA, TARGET_KEY), [])
            self.lbl_gnome.set_text(
                f"GNOME Switch Input: {', '.join(gnome_switch) or '(none)'}"
            )
            self._check_conflicts()
