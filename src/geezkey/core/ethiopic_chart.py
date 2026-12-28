"""Ethiopic syllable family chart and prefix search module.

Pure Python module with standard-library only (no GTK, IBus, or disk I/O).
Generated dynamically from Unicode code points (U+1200 to U+137F).
Strictly enforces privacy: never logs, prints, or stores user text.
"""

from __future__ import annotations

from typing import NamedTuple
import unicodedata


class EthiopicFamily(NamedTuple):
    """Represents a standard Ethiopic syllable family."""

    base_code_point: int
    latin_name: str
    forms: list[str]
    eighth_form: str | None = None


def _build_families() -> list[EthiopicFamily]:
    """Dynamically construct all 37 standard 7-form Ethiopic syllable families."""
    result: list[EthiopicFamily] = []

    for base_cp in range(0x1200, 0x1360, 8):
        names: list[str] = []
        for offset in range(7):
            try:
                nm = unicodedata.name(chr(base_cp + offset))
            except ValueError:
                nm = None
            names.append(nm or "")

        # Only rows where all 7 positions are valid Ethiopic syllables
        if not all("ETHIOPIC SYLLABLE" in n for n in names):
            continue

        # Extract Latin consonant name from first syllable's Unicode name
        # e.g., 'ETHIOPIC SYLLABLE SHA' -> 'sh'
        # e.g., 'ETHIOPIC SYLLABLE GLOTTAL A' -> 'glottal'
        parts = names[0].replace("ETHIOPIC SYLLABLE ", "").split()
        first_token = parts[0]
        if first_token.endswith("A") and len(first_token) > 1:
            latin = first_token[:-1].lower()
        else:
            latin = first_token.lower()

        forms = [chr(base_cp + i) for i in range(7)]

        eighth: str | None = None
        cp_8 = base_cp + 7
        try:
            eighth_char = chr(cp_8)
            unicodedata.name(eighth_char)
            eighth = eighth_char
        except ValueError:
            eighth = None

        result.append(EthiopicFamily(base_cp, latin, forms, eighth))

    return result


_ALL_FAMILIES: list[EthiopicFamily] = _build_families()

# Transliteration aliases for search convenience
_SEARCH_ALIASES: dict[str, list[str]] = {
    "tz": ["ts"],
}


def families() -> list[EthiopicFamily]:
    """Return every Ethiopic syllable family row in U+1200 to U+137F (37 families)."""
    return list(_ALL_FAMILIES)


def search_families(query: str) -> list[EthiopicFamily]:
    """Search families by Latin consonant name prefix, case-insensitive.

    Matches in stable code-point order.
    Empty query returns all families; unknown query returns empty list.
    """
    q = query.strip().lower()
    if not q:
        return families()

    matched: list[EthiopicFamily] = []
    for fam in _ALL_FAMILIES:
        aliases = _SEARCH_ALIASES.get(fam.latin_name, [])
        if fam.latin_name.startswith(q) or any(alias.startswith(q) for alias in aliases):
            matched.append(fam)

    return matched


def extra_characters(query: str = "") -> dict[str, list[str]]:
    """Search Ethiopic characters outside the standard syllable rows."""
    from geezkey.core.labialized import family_with_ua

    shown = {char for family in families() for char in family_with_ua(family.forms)}
    result = {}
    query = query.strip().casefold()
    for label, start, end in (
        ("Punctuation", 0x1360, 0x1369),
        ("Numerals", 0x1369, 0x137D),
        ("More letters and marks", 0x1200, 0x1360),
        ("Supplement", 0x1380, 0x13A0),
        ("Extended", 0x2D80, 0x2DE0),
        ("Extended A", 0xAB00, 0xAB30),
        ("Extended B", 0x1E7E0, 0x1E800),
    ):
        chars = []
        for code in range(start, end):
            char = chr(code)
            name = unicodedata.name(char, "")
            if char in shown or not name.startswith("ETHIOPIC "):
                continue
            if not query or query == char or query in (name + " " + label).casefold():
                chars.append(char)
        if chars:
            result[label] = chars
    return result
