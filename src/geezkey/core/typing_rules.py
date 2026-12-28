"""Case-sensitive layout rules. Input names describe physical US keyboard keys."""

from geezkey.core.vowels import KEY_SHORT_LABELS

MAX_KEYS = 8
KEYS = {(key, False): label.lower() for key, label in KEY_SHORT_LABELS.items()}
_SHIFT = str.maketrans("`1234567890-=[]\\;',./", '~!@#$%^&*()_+{}|:"<>?')
KEYS.update({(key, True): label.translate(_SHIFT) for key, label in KEY_SHORT_LABELS.items()})
EVENTS = {symbol: event for event, symbol in KEYS.items()}


def sequence_error(sequence: str, break_key: str | None) -> str:
    if not isinstance(sequence, str) or not 1 <= len(sequence) <= MAX_KEYS:
        return f"Use 1 to {MAX_KEYS} keys."
    if any(c not in EVENTS for c in sequence):
        return "Use English letters, digits or keyboard punctuation without spaces."
    if any(EVENTS[c] == (break_key, False) for c in sequence):
        return "The break key separates syllables. Choose another key."
    return ""


def overlaps(sequence: str, rules: dict[str, str]) -> list[str]:
    return sorted(other for other in rules if other != sequence and
                  (other.startswith(sequence) or sequence.startswith(other)))
