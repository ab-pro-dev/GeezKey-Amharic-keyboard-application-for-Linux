"""Shortcuts page for switching help and customizable letter shortcuts."""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any, Callable

import gi

gi.require_version("Gtk", "4.0")
try:
    gi.require_version("Adw", "1")
    from gi.repository import Adw
    HAS_ADW = True
except (ValueError, ImportError):
    HAS_ADW = False

from gi.repository import Gtk

from geezkey.app.chord_editor_dialog import ChordEditorDialog
from geezkey.core.chords import reset_chords
from geezkey.core.config_manager import ConfigManager, write_private_json
from geezkey.core.labialized import effective_chords, format_chord_display
from geezkey.core.layout_manager import get_active_layout
from geezkey.services.shortcut_service import restore_legacy_backup_entry
from geezkey.services.input_source_service import detect_desktop_family

SWITCHING_HELP_TITLE = "Switching between English and Amharic"
SWITCHING_HELP_TEXT = (
    "Use your desktop's input-source switcher to turn GeezKey on or off. "
    "The shortcut is commonly Super+Space, but it depends on your desktop. "
    "You can also use the desktop's keyboard or input-method settings."
)

NOTE_DEFAULT = "Works while GeezKey Amharic input is on."
NOTE_CUSTOMIZED = (
    "These shortcuts no longer follow the key assignments. Use Reset to default to follow them again."
)


def detect_keyboard_settings_command(
    xdg_current_desktop: str | None = None,
    which_fn: Callable[[str], str | None] = shutil.which,
) -> list[str] | None:
    """Return command argv for the desktop's keyboard settings tool, or None if unavailable."""
    desktop = detect_desktop_family(
        None if xdg_current_desktop is None else {"XDG_CURRENT_DESKTOP": xdg_current_desktop}
    )

    candidates: list[list[str]] = []
    if desktop == "gnome":
        candidates.append(["gnome-control-center", "keyboard"])
    elif desktop == "cinnamon":
        candidates.append(["cinnamon-settings", "keyboard"])
    elif desktop == "xfce":
        candidates.append(["xfce4-keyboard-settings"])
    elif desktop == "kde":
        candidates.append(["systemsettings", "kcm_keyboard"])

    for cmd in candidates:
        try:
            if which_fn(cmd[0]) is not None:
                return cmd
        except Exception:
            pass
    return None


def open_keyboard_settings(
    cmd: list[str] | None = None,
) -> tuple[bool, str]:
    """Start the desktop's keyboard settings tool without a shell. Never raises."""
    if cmd is None:
        cmd = detect_keyboard_settings_command()
    if not cmd:
        return False, "No desktop keyboard settings tool found."

    try:
        subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return True, f"Opened {' '.join(cmd)}"
    except Exception as exc:
        return False, f"Could not open keyboard settings: {exc}"


def has_nonempty_shortcuts_backup(config_manager: ConfigManager) -> bool:
    """Return True if config.json has a non-empty legacy shortcuts_backup dict."""
    if not config_manager.config_file.is_file():
        return False
    try:
        with open(config_manager.config_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            backups = data.get("shortcuts_backup")
            return isinstance(backups, dict) and len(backups) > 0
    except Exception:
        pass
    return False


def restore_legacy_shortcuts_backup(
    config_manager: ConfigManager,
    restore_fn: Callable[[str, str, str], tuple[bool, str]] = restore_legacy_backup_entry,
) -> tuple[bool, str]:
    """Restore any legacy shortcuts_backup entries and remove the backup key.

    Never raises; returns (success, message).
    """
    if not config_manager.config_file.is_file():
        return False, "Nothing to restore"

    try:
        with open(config_manager.config_file, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as exc:
        return False, f"Could not read config: {exc}"

    if not isinstance(data, dict):
        return False, "Nothing to restore"

    backups = data.get("shortcuts_backup")
    if not isinstance(backups, dict) or len(backups) == 0:
        return False, "Nothing to restore"

    errors: list[str] = []
    for entry_key, raw_val in list(backups.items()):
        if not isinstance(entry_key, str) or " " not in entry_key:
            continue
        schema, key_name = entry_key.split(" ", 1)
        ok, msg = restore_fn(schema, key_name, str(raw_val))
        if not ok:
            errors.append(msg)

    # Clear the backup key from config.json
    data.pop("shortcuts_backup", None)
    try:
        write_private_json(config_manager.config_file, data, dir=config_manager.config_dir)
    except Exception as exc:
        return False, f"Failed to update config: {exc}"

    if errors:
        return True, f"Cleared backup ({'; '.join(errors)})"
    return True, "Restored your previous system shortcuts"


def build_labialized_flow(
    config_manager: ConfigManager,
    on_card_clicked: Callable[[str], None] | None = None,
) -> Gtk.FlowBox:
    """Build a wrapping FlowBox displaying customizable letter shortcuts."""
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

    if not chords:
        empty_lbl = Gtk.Label(label="No letter shortcuts assigned.")
        empty_lbl.add_css_class("dim-label")
        empty_lbl.set_margin_top(12)
        empty_lbl.set_margin_bottom(12)
        flow.append(empty_lbl)
        return flow

    for chord_key, char in sorted(chords.items(), key=chord_sort_key):
        btn = Gtk.Button()
        btn.add_css_class("chord-card-button")
        btn.add_css_class("card")
        btn.set_tooltip_text(f"Edit shortcut {format_chord_display(chord_key)}")

        card_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        card_box.set_margin_start(6)
        card_box.set_margin_end(6)
        card_box.set_margin_top(4)
        card_box.set_margin_bottom(4)

        lbl_combo = Gtk.Label(label=format_chord_display(chord_key))
        lbl_combo.set_halign(Gtk.Align.START)
        lbl_combo.set_margin_start(4)

        lbl_char = Gtk.Label(label=char)
        lbl_char.add_css_class("ethiopic")
        lbl_char.set_halign(Gtk.Align.END)
        lbl_char.set_hexpand(True)
        lbl_char.set_margin_end(4)

        card_box.append(lbl_combo)
        card_box.append(lbl_char)
        btn.set_child(card_box)

        if on_card_clicked:
            btn.connect("clicked", lambda _b, ck=chord_key: on_card_clicked(ck))

        flow.append(btn)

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
            # 1. Switching between English and Amharic help card
            help_group = Adw.PreferencesGroup(
                title=SWITCHING_HELP_TITLE,
            )

            help_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            help_card.add_css_class("card")
            help_card.set_margin_top(4)
            help_card.set_margin_bottom(4)

            help_lbl = Gtk.Label(label=SWITCHING_HELP_TEXT, halign=Gtk.Align.START)
            help_lbl.set_wrap(True)
            help_lbl.set_margin_top(12)
            help_lbl.set_margin_start(14)
            help_lbl.set_margin_end(14)
            help_card.append(help_lbl)

            actions_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            actions_row.set_margin_start(14)
            actions_row.set_margin_end(14)
            actions_row.set_margin_bottom(12)

            settings_cmd = detect_keyboard_settings_command()
            self.btn_open_settings = Gtk.Button(label="Open Keyboard Settings")
            self.btn_open_settings.connect(
                "clicked", lambda _: self._on_open_settings_clicked()
            )
            self.btn_open_settings.set_visible(settings_cmd is not None)
            actions_row.append(self.btn_open_settings)

            self.btn_restore_legacy = Gtk.Button(
                label="Restore my previous system shortcuts"
            )
            self.btn_restore_legacy.add_css_class("flat")
            self.btn_restore_legacy.connect(
                "clicked", lambda _: self._on_restore_legacy_clicked()
            )
            self.btn_restore_legacy.set_visible(
                has_nonempty_shortcuts_backup(self.config_manager)
            )
            actions_row.append(self.btn_restore_legacy)

            if settings_cmd is not None or has_nonempty_shortcuts_backup(self.config_manager):
                help_card.append(actions_row)
            else:
                help_lbl.set_margin_bottom(12)

            help_group.add(help_card)
            self.add(help_group)

            # 2. Letter Shortcuts Group
            self.lab_group = Adw.PreferencesGroup(
                title="Letter shortcuts",
                description=NOTE_DEFAULT,
            )

            # Header actions: Customized badge, Add shortcut button, "..." menu
            suffix_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            suffix_box.set_valign(Gtk.Align.CENTER)

            self.badge_customized = Gtk.Label(label="Customized")
            self.badge_customized.add_css_class("custom-badge")
            self.badge_customized.set_visible(False)
            suffix_box.append(self.badge_customized)

            self.btn_add = Gtk.Button.new_from_icon_name("list-add-symbolic")
            self.btn_add.set_tooltip_text("Add shortcut")
            self.btn_add.connect("clicked", lambda _: self._open_editor_dialog(None))
            suffix_box.append(self.btn_add)

            # "..." menu button with "Reset to default"
            popover = Gtk.Popover()
            pop_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            pop_box.set_margin_top(6)
            pop_box.set_margin_bottom(6)
            pop_box.set_margin_start(6)
            pop_box.set_margin_end(6)
            self.btn_reset_chords = Gtk.Button(label="Reset to default")
            self.btn_reset_chords.add_css_class("flat")

            def _on_reset_menu_clicked(_: Any) -> None:
                popover.popdown()
                self._on_reset_chords_clicked()

            self.btn_reset_chords.connect("clicked", _on_reset_menu_clicked)
            pop_box.append(self.btn_reset_chords)
            popover.set_child(pop_box)

            self.btn_menu = Gtk.MenuButton()
            self.btn_menu.set_icon_name("view-more-symbolic")
            self.btn_menu.set_tooltip_text("More")
            self.btn_menu.set_popover(popover)
            suffix_box.append(self.btn_menu)

            self.lab_group.set_header_suffix(suffix_box)

            self.flow_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            self.lab_group.add(self.flow_container)
            self.add(self.lab_group)

            self._refresh_shortcuts_ui()

        def _on_open_settings_clicked(self) -> None:
            ok, msg = open_keyboard_settings()
            if not ok:
                self._show_toast(msg)

        def _on_restore_legacy_clicked(self) -> None:
            ok, msg = restore_legacy_shortcuts_backup(self.config_manager)
            self.btn_restore_legacy.set_visible(
                has_nonempty_shortcuts_backup(self.config_manager)
            )
            self._show_toast(msg)

        def _open_editor_dialog(self, chord: str | None = None) -> None:
            active_name = get_active_layout(self.config_manager)
            win = self.get_root() if hasattr(self, "get_root") else None
            parent_win = win if isinstance(win, Gtk.Window) else None
            dialog = ChordEditorDialog(
                parent_window=parent_win,
                config_manager=self.config_manager,
                layout_name=active_name,
                chord=chord,
                on_saved=self._refresh_shortcuts_ui,
                on_toast=self._show_toast,
            )
            dialog.present()

        def _show_toast(self, msg: str) -> None:
            win = self.get_root() if hasattr(self, "get_root") else None
            if win and hasattr(win, "add_toast") and HAS_ADW and hasattr(Adw, "Toast"):
                win.add_toast(Adw.Toast.new(msg))

        def _on_reset_chords_clicked(self) -> None:
            win = self.get_root() if hasattr(self, "get_root") else None
            parent_win = win if isinstance(win, Gtk.Window) else None

            def do_reset() -> None:
                active_name = get_active_layout(self.config_manager)
                layout, _ = self.config_manager.load_layout(active_name)
                if isinstance(layout, dict):
                    reset_chords(layout)
                    save_res = self.config_manager.save_layout(active_name, layout)
                    if save_res.ok:
                        self._show_toast("Reset letter shortcuts to default. Applies when you click into a text field.")
                        self._refresh_shortcuts_ui()

            if hasattr(Adw, "AlertDialog"):
                dialog = Adw.AlertDialog(
                    heading="Reset all letter shortcuts to default?",
                    body="Any customized letter shortcuts will be removed. The shortcuts will follow the key assignments again.",
                )
                dialog.add_response("cancel", "Cancel")
                dialog.add_response("reset", "Reset")
                dialog.set_response_appearance("reset", Adw.ResponseAppearance.DESTRUCTIVE)
                dialog.set_default_response("cancel")
                dialog.set_close_response("cancel")

                def on_dialog_response(_d: Any, response: str) -> None:
                    if response == "reset":
                        do_reset()

                dialog.connect("response", on_dialog_response)
                if parent_win:
                    dialog.present(parent_win)
                else:
                    do_reset()
            elif hasattr(Gtk, "AlertDialog"):
                alert = Gtk.AlertDialog(
                    message="Reset all letter shortcuts to default?",
                    detail="Any customized letter shortcuts will be removed. The shortcuts will follow the key assignments again.",
                    buttons=["Cancel", "Reset"],
                    cancel_button=0,
                    default_button=1,
                )

                def on_alert_finish(_a: Any, res: Any) -> None:
                    try:
                        if alert.choose_finish(res) == 1:
                            do_reset()
                    except Exception:
                        pass

                alert.choose(parent_win, None, on_alert_finish)
            else:
                do_reset()

        def _refresh_shortcuts_ui(self) -> None:
            active_name = get_active_layout(self.config_manager)
            try:
                layout, _ = self.config_manager.load_layout(active_name)
            except Exception:
                layout = None

            is_custom = isinstance(layout, dict) and "chords" in layout
            self.badge_customized.set_visible(is_custom)
            self.btn_reset_chords.set_sensitive(is_custom)
            self.lab_group.set_description(NOTE_CUSTOMIZED if is_custom else NOTE_DEFAULT)

            # Rebuild flow
            while first := self.flow_container.get_first_child():
                self.flow_container.remove(first)

            new_flow = build_labialized_flow(
                self.config_manager, on_card_clicked=self._open_editor_dialog
            )
            self.flow_container.append(new_flow)

        def reload_layout(self, _layout_key: str | None = None) -> None:
            """Reload and refresh shortcuts when layout changes."""
            self._refresh_shortcuts_ui()

else:

    class ShortcutsPage(Gtk.Box):
        """Shortcuts management page fallback for plain GTK 4."""

        def __init__(self, config_manager: ConfigManager, **kwargs: Any) -> None:
            super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0, **kwargs)
            self.config_manager = config_manager
            self._build_ui()

        def _build_ui(self) -> None:
            scroller = Gtk.ScrolledWindow()
            scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroller.set_vexpand(True)
            scroller.set_hexpand(True)

            content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
            content.set_margin_top(20)
            content.set_margin_bottom(20)
            content.set_margin_start(20)
            content.set_margin_end(20)

            title = Gtk.Label(label="Shortcuts", halign=Gtk.Align.START)
            title.add_css_class("title-2")
            content.append(title)

            # 1. Switching help card
            help_title = Gtk.Label(label=SWITCHING_HELP_TITLE, halign=Gtk.Align.START)
            help_title.add_css_class("title-3")
            content.append(help_title)

            help_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            help_card.add_css_class("card")

            help_lbl = Gtk.Label(label=SWITCHING_HELP_TEXT, halign=Gtk.Align.START)
            help_lbl.set_wrap(True)
            help_lbl.set_margin_top(10)
            help_lbl.set_margin_start(12)
            help_lbl.set_margin_end(12)
            help_card.append(help_lbl)

            actions_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            actions_row.set_margin_start(12)
            actions_row.set_margin_end(12)
            actions_row.set_margin_bottom(10)

            settings_cmd = detect_keyboard_settings_command()
            self.btn_open_settings = Gtk.Button(label="Open Keyboard Settings")
            self.btn_open_settings.connect("clicked", lambda _: open_keyboard_settings())
            self.btn_open_settings.set_visible(settings_cmd is not None)
            actions_row.append(self.btn_open_settings)

            self.btn_restore_legacy = Gtk.Button(
                label="Restore my previous system shortcuts"
            )
            self.btn_restore_legacy.add_css_class("flat")
            self.btn_restore_legacy.connect(
                "clicked", lambda _: self._on_restore_legacy_clicked()
            )
            self.btn_restore_legacy.set_visible(
                has_nonempty_shortcuts_backup(self.config_manager)
            )
            actions_row.append(self.btn_restore_legacy)

            if settings_cmd is not None or has_nonempty_shortcuts_backup(self.config_manager):
                help_card.append(actions_row)
            else:
                help_lbl.set_margin_bottom(10)

            content.append(help_card)

            # 2. Letter shortcuts header
            sec_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            sec_header.set_margin_top(8)

            lab_title = Gtk.Label(label="Letter shortcuts", halign=Gtk.Align.START)
            lab_title.add_css_class("title-3")
            sec_header.append(lab_title)

            self.badge_customized = Gtk.Label(label="Customized")
            self.badge_customized.add_css_class("custom-badge")
            self.badge_customized.set_visible(False)
            sec_header.append(self.badge_customized)

            spacer = Gtk.Box()
            spacer.set_hexpand(True)
            sec_header.append(spacer)

            self.btn_add = Gtk.Button.new_from_icon_name("list-add-symbolic")
            self.btn_add.set_tooltip_text("Add shortcut")
            self.btn_add.connect("clicked", lambda _: self._open_editor_dialog(None))
            sec_header.append(self.btn_add)

            # "..." menu button with "Reset to default"
            popover = Gtk.Popover()
            pop_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            pop_box.set_margin_top(6)
            pop_box.set_margin_bottom(6)
            pop_box.set_margin_start(6)
            pop_box.set_margin_end(6)
            self.btn_reset_chords = Gtk.Button(label="Reset to default")
            self.btn_reset_chords.add_css_class("flat")

            def _on_reset_menu_clicked(_: Any) -> None:
                popover.popdown()
                self._on_reset_chords_clicked()

            self.btn_reset_chords.connect("clicked", _on_reset_menu_clicked)
            pop_box.append(self.btn_reset_chords)
            popover.set_child(pop_box)

            self.btn_menu = Gtk.MenuButton()
            self.btn_menu.set_icon_name("view-more-symbolic")
            self.btn_menu.set_tooltip_text("More")
            self.btn_menu.set_popover(popover)
            sec_header.append(self.btn_menu)

            content.append(sec_header)

            self.lbl_lab_note = Gtk.Label(label=NOTE_DEFAULT, halign=Gtk.Align.START)
            self.lbl_lab_note.add_css_class("dim-label")
            self.lbl_lab_note.set_wrap(True)
            content.append(self.lbl_lab_note)

            self.flow_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            content.append(self.flow_container)

            scroller.set_child(content)
            self.append(scroller)

            self._refresh_shortcuts_ui()

        def _on_restore_legacy_clicked(self) -> None:
            restore_legacy_shortcuts_backup(self.config_manager)
            self.btn_restore_legacy.set_visible(
                has_nonempty_shortcuts_backup(self.config_manager)
            )

        def _open_editor_dialog(self, chord: str | None = None) -> None:
            active_name = get_active_layout(self.config_manager)
            win = self.get_root() if hasattr(self, "get_root") else None
            parent_win = win if isinstance(win, Gtk.Window) else None
            dialog = ChordEditorDialog(
                parent_window=parent_win,
                config_manager=self.config_manager,
                layout_name=active_name,
                chord=chord,
                on_saved=self._refresh_shortcuts_ui,
                on_toast=self._show_toast,
            )
            dialog.present()

        def _show_toast(self, _msg: str) -> None:
            pass

        def _on_reset_chords_clicked(self) -> None:
            win = self.get_root() if hasattr(self, "get_root") else None
            parent_win = win if isinstance(win, Gtk.Window) else None

            def do_reset() -> None:
                active_name = get_active_layout(self.config_manager)
                layout, _ = self.config_manager.load_layout(active_name)
                if isinstance(layout, dict):
                    reset_chords(layout)
                    save_res = self.config_manager.save_layout(active_name, layout)
                    if save_res.ok:
                        self._refresh_shortcuts_ui()

            if hasattr(Gtk, "AlertDialog"):
                alert = Gtk.AlertDialog(
                    message="Reset all letter shortcuts to default?",
                    detail="Any customized letter shortcuts will be removed. The shortcuts will follow the key assignments again.",
                    buttons=["Cancel", "Reset"],
                    cancel_button=0,
                    default_button=1,
                )

                def on_alert_finish(_a: Any, res: Any) -> None:
                    try:
                        if alert.choose_finish(res) == 1:
                            do_reset()
                    except Exception:
                        pass

                alert.choose(parent_win, None, on_alert_finish)
            else:
                do_reset()

        def _refresh_shortcuts_ui(self) -> None:
            active_name = get_active_layout(self.config_manager)
            try:
                layout, _ = self.config_manager.load_layout(active_name)
            except Exception:
                layout = None

            is_custom = isinstance(layout, dict) and "chords" in layout
            self.badge_customized.set_visible(is_custom)
            self.btn_reset_chords.set_sensitive(is_custom)
            self.lbl_lab_note.set_text(NOTE_CUSTOMIZED if is_custom else NOTE_DEFAULT)

            while first := self.flow_container.get_first_child():
                self.flow_container.remove(first)

            new_flow = build_labialized_flow(
                self.config_manager, on_card_clicked=self._open_editor_dialog
            )
            self.flow_container.append(new_flow)

        def reload_layout(self, _layout_key: str | None = None) -> None:
            self._refresh_shortcuts_ui()
