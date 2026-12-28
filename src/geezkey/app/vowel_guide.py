"""Shared, layout-aware vowel guide for practice and the keyboard preview."""

from typing import Any

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk

from geezkey.core.labialized import family_with_ua, ua_available
from geezkey.core.typing_rules import EVENTS
from geezkey.core.vowels import get_vowel_sequences, key_to_typing_char


def get_quick_guide_data(
    layout_data: dict[str, Any] | None, letter: str = "h"
) -> list[tuple[str, str]] | None:
    """Pair a key's forms and custom spellings with their outputs."""
    if not isinstance(layout_data, dict):
        return None

    layers = layout_data.get("layers", {})
    if not isinstance(layers, dict):
        return None

    if letter not in EVENTS:
        return None
    key, shift = EVENTS[letter]
    layer = layers.get("shift" if shift else "base", {})
    if not isinstance(layer, dict):
        return None
    custom = {"+".join(seq): char for seq, char in layout_data.get("typing_rules", {}).items()
              if seq.startswith(letter)}
    family = layer.get(key)
    if not isinstance(family, list) or len(family) < 7:
        return list(custom.items()) or None

    seqs = get_vowel_sequences(layout_data)

    items: list[tuple[str, str]] = []
    for form_num in (1, 2, 3, 4, 5, 6, 7):
        char = str(family[form_num - 1])
        if form_num == 6:
            items.append((letter, char))
        elif form_num in seqs:
            parts = [letter] + [key_to_typing_char(k) for k in seqs[form_num]]
            items.append(("+".join(parts), char))

    if ua_available(seqs):
        forms = family_with_ua(family)
        if len(forms) == 8:
            items.append((f"{letter}+u+a", forms[7]))
    combos = dict(items)
    combos.update(custom)
    return list(combos.items())


class VowelGuide(Gtk.FlowBox):
    """A wrapping row of Ethiopic forms with their input sequences."""

    def __init__(self) -> None:
        super().__init__(
            selection_mode=Gtk.SelectionMode.NONE, homogeneous=True,
            column_spacing=4, row_spacing=8, min_children_per_line=1,
            max_children_per_line=8,
        )
        self.add_css_class("quick-guide-card")
        self.tiles: dict[str, Gtk.Box] = {}

    def display(self, items: list[tuple[str, str]] | None) -> None:
        self.tiles.clear()
        self.set_visible(bool(items))
        while child := self.get_first_child():
            self.remove(child)
        for combo, char in items or []:
            tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            tile.add_css_class("guide-tile")
            glyph = Gtk.Label(label=char)
            glyph.add_css_class("ethiopic")
            tile.append(glyph)
            tile.append(Gtk.Label(label=combo))
            self.append(tile)
            self.tiles[combo] = tile
