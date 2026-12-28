"""Pure, GTK-free and IBus-free compose engine for GeezKey.

Implements the vowel-combination state machine (IDLE, PENDING_CONSONANT, PENDING_VOWEL)
using a prefix tree (trie) of 1-to-3-key vowel sequences.
Supports layout format v2 and backward compatibility for legacy v1 layouts.
Strictly enforces privacy: never logs, prints, or stores typed text.
"""

from __future__ import annotations

from copy import copy
from dataclasses import dataclass, replace
from enum import Enum, auto
from typing import Any

from geezkey.core.consonant_sequences import get_break_key, get_consonant_sequences
from geezkey.core.labialized import family_with_ua, ua_available
from geezkey.core.layout_v2 import convert_v1_to_v2
from geezkey.core.standalone_tables import get_standalone_tables
from geezkey.core.typing_rules import EVENTS, KEYS
from geezkey.core.validation import ALLOWED_KEYS
from geezkey.core.vowels import get_vowel_sequences, key_to_typing_char


class ComposeMode(Enum):
    """Internal state for the vowel compose engine."""

    IDLE = auto()
    PENDING_RULE = auto()
    PENDING_CONSONANT = auto()
    PENDING_VOWEL = auto()


@dataclass(frozen=True)
class ComposeAction:
    """Action returned by ComposeEngine after processing an event."""

    commit_text: str | None = None
    preedit_text: str | None = None
    restart_timer: bool = False
    stop_timer: bool = False
    consumed: bool = False


class _TrieNode:
    """Node in the vowel-sequence prefix tree."""

    __slots__ = ("form", "children")

    def __init__(self) -> None:
        self.form: int | None = None
        self.children: dict[str, _TrieNode] = {}


class _CTrieNode:
    """Node in the consonant-sequence prefix tree."""

    __slots__ = ("target_family", "children")

    def __init__(self) -> None:
        self.target_family: list[str] | None = None
        self.children: dict[str, _CTrieNode] = {}


class ComposeEngine:
    """Pure compose engine translating keystrokes into Ethiopic vowel-combinations."""

    def __init__(self, layout: dict[str, Any] | Any) -> None:
        self.layout: dict[str, Any] = layout if isinstance(layout, dict) else {}
        self._seq_root = _TrieNode()
        self._cseq_root = _CTrieNode()
        self._family_u: _TrieNode | None = None
        self._break_key: str | None = None
        self._standalone_vowels: list[str] = []
        self._standalone_tries: dict[str, _TrieNode] = {}
        self._standalone_families: dict[str, list[str]] = {}

        self._base_families: dict[str, list[str]] = {}
        self._base_direct: dict[str, str] = {}
        self._shift_families: dict[str, list[str]] = {}
        self._shift_direct: dict[str, str] = {}

        raw_rules = self.layout.get("typing_rules")
        self._rules = dict(raw_rules) if isinstance(raw_rules, dict) else {}
        self._prefixes = {seq[:i] for seq in self._rules for i in range(1, len(seq) + 1)}
        self._load_layout(layout)
        self._reset_state()

    def _load_layout(self, layout: dict[str, Any] | Any) -> None:
        if not isinstance(layout, dict):
            return

        schema_ver = layout.get("schema_version")
        if schema_ver == 1:
            layout_data = convert_v1_to_v2(layout)
        else:
            layout_data = layout

        seqs = get_vowel_sequences(layout_data)
        self._seq_root = _TrieNode()
        for form_num, seq in seqs.items():
            node = self._seq_root
            for k in seq:
                node = node.children.setdefault(k, _TrieNode())
            node.form = form_num

        # Only families with an eighth form use this branch. Standalone vowels
        # and seven-form families keep the original U node and its children.
        if ua_available(seqs):
            u = self._seq_root.children["KEY_U"]
            self._family_u = _TrieNode()
            self._family_u.form = u.form
            self._family_u.children = {**u.children, "KEY_A": _TrieNode()}
            self._family_u.children["KEY_A"].form = 8

        standalone_raw = layout_data.get("standalone_vowels")
        if isinstance(standalone_raw, list) and len(standalone_raw) == 7:
            self._standalone_vowels = [str(x) for x in standalone_raw]

        self._standalone_tries = {}
        self._standalone_families = {}
        for st_layer, table in get_standalone_tables(layout_data).items():
            fam = table.get("family")
            seqs_raw = table.get("sequences")
            if isinstance(fam, list) and len(fam) == 7 and isinstance(seqs_raw, dict):
                self._standalone_families[st_layer] = [str(x) for x in fam]
                st_root = _TrieNode()
                for form_str, seq in seqs_raw.items():
                    try:
                        form_num = int(form_str)
                    except (ValueError, TypeError):
                        continue
                    if 1 <= form_num <= 7 and isinstance(seq, list) and 1 <= len(seq) <= 3:
                        if all(isinstance(k, str) and k in ALLOWED_KEYS and k != "KEY_SPACE" for k in seq):
                            node = st_root
                            for k in seq:
                                node = node.children.setdefault(k, _TrieNode())
                            node.form = form_num
                self._standalone_tries[st_layer] = st_root

        layers = layout_data.get("layers")
        if isinstance(layers, dict):
            base_raw = layers.get("base")
            if isinstance(base_raw, dict):
                for k, v in base_raw.items():
                    if k in ALLOWED_KEYS:
                        if isinstance(v, list) and len(v) in (7, 8):
                            self._base_families[k] = family_with_ua([str(x) for x in v])
                        elif isinstance(v, str):
                            self._base_direct[k] = v

            shift_raw = layers.get("shift")
            if isinstance(shift_raw, dict):
                for k, v in shift_raw.items():
                    if k in ALLOWED_KEYS:
                        if isinstance(v, list) and len(v) in (7, 8):
                            self._shift_families[k] = family_with_ua([str(x) for x in v])
                        elif isinstance(v, str):
                            self._shift_direct[k] = v

        self._cseq_root = _CTrieNode()
        for entry in get_consonant_sequences(layout_data):
            t_key = entry["target"]["key"]
            t_layer = entry["target"]["layer"]
            t_fam = (
                self._base_families.get(t_key)
                if t_layer == "base"
                else self._shift_families.get(t_key)
            )
            if t_fam is None:
                continue
            cnode = self._cseq_root
            for k in entry["keys"]:
                cnode = cnode.children.setdefault(k, _CTrieNode())
            cnode.target_family = t_fam

        self._break_key = get_break_key(layout_data)

    def _reset_state(self) -> None:
        self._mode = ComposeMode.IDLE
        self._rule_buffer = ""
        self._pending_char: str | None = None
        self._current_family: list[str] | None = None
        self._cseq_node: _CTrieNode | None = None
        self._seq_node: _TrieNode | None = None
        self._active_standalone_layer: str | None = None
        self._typed_seq: list[str] = []
        self._last_complete_form: int | None = None
        self._last_complete_len: int = 0

    def _finalize_pending_text(self) -> str | None:
        """Resolve the text to commit for the current pending state."""
        if self._mode == ComposeMode.IDLE:
            return None
        if self._seq_node is None:
            return self._pending_char
        if self._last_complete_form is not None:
            if self._mode == ComposeMode.PENDING_CONSONANT and self._current_family is not None:
                matched = self._current_family[self._last_complete_form - 1]
            else:
                matched = self._get_standalone_char(
                    self._last_complete_form, self._active_standalone_layer
                )
            trailing = self._typed_seq[self._last_complete_len:]
            return matched + "".join(key_to_typing_char(k) for k in trailing)
        trailing_text = "".join(key_to_typing_char(k) for k in self._typed_seq)
        if self._mode == ComposeMode.PENDING_CONSONANT and self._current_family is not None:
            return self._current_family[5] + trailing_text
        return trailing_text or None

    @property
    def has_pending(self) -> bool:
        """True if there is currently a pending preedit character."""
        return self._mode != ComposeMode.IDLE

    @property
    def pending_text(self) -> str | None:
        """Current preedit string, or None if idle."""
        return self._pending_char or None if self._pending_char is not None else None

    @property
    def mode(self) -> ComposeMode:
        """Current ComposeMode enum."""
        return self._mode

    def reset(self) -> None:
        """Reset the engine to IDLE state without returning any commit action."""
        self._reset_state()

    def commit_pending(self) -> ComposeAction:
        """Commit whatever is currently pending and transition to IDLE."""
        if self._mode != ComposeMode.IDLE:
            commit = self._finalize_pending_text()
            self._reset_state()
            if commit:
                return ComposeAction(
                    commit_text=commit,
                    preedit_text=None,
                    stop_timer=True,
                    consumed=True,
                )
        return ComposeAction(consumed=False)

    def on_timeout(self) -> ComposeAction:
        """Timer expired while pending: commit current character and transition to IDLE."""
        if self._mode != ComposeMode.IDLE:
            commit = self._finalize_pending_text()
            self._reset_state()
            if commit:
                return ComposeAction(
                    commit_text=commit,
                    preedit_text=None,
                    stop_timer=True,
                    consumed=True,
                )
        return ComposeAction(consumed=False)

    def on_backspace(self) -> ComposeAction:
        """Backspace pressed: if pending, cancel preedit and consume key; otherwise passthrough."""
        if self._mode != ComposeMode.IDLE:
            self._reset_state()
            return ComposeAction(
                commit_text=None,
                preedit_text=None,
                stop_timer=True,
                consumed=True,
            )
        return ComposeAction(consumed=False)

    def on_escape(self) -> ComposeAction:
        """Escape pressed: if pending, commit current character and pass Escape through."""
        if self._mode != ComposeMode.IDLE:
            commit = self._finalize_pending_text()
            self._reset_state()
            return ComposeAction(
                commit_text=commit,
                preedit_text=None,
                stop_timer=True,
                consumed=False,
            )
        return ComposeAction(consumed=False)

    def _extends_syllable(self, key: str, shift: bool) -> bool:
        """Vowels and digraphs inside a syllable precede a new rule."""
        if self._seq_node is not None:
            return (shift == (self._active_standalone_layer == "shift")
                    and key in self._seq_node.children)
        return self._mode == ComposeMode.PENDING_CONSONANT and not shift and (
            key in self._seq_root.children
            or (self._cseq_node is not None and key in self._cseq_node.children)
        )

    def _replay(self, text: str) -> ComposeAction:
        """Resolve one buffered prefix, replaying unmatched keys without losing input.

        The first native syllable wins when longer (b can change without
        changing ba). An exact custom match wins ties. Each pass consumes at
        least one symbol, so replay is bounded by the maximum rule length.
        """
        self._reset_state()
        match = next((text[:i] for i in range(len(text), 0, -1) if text[:i] in self._rules), "")
        key, shift = EVENTS[text[0]]
        action = self._standard_key(key, shift)
        used = 1
        while used < len(text) and self._extends_syllable(*EVENTS[text[used]]):
            action = self._standard_key(*EVENTS[text[used]])
            used += 1
        if len(match) >= used:
            self._reset_state()
            action = ComposeAction(commit_text=self._rules[match], consumed=True, stop_timer=True)
            used = len(match)
        elif not action.consumed:
            # The first key was already swallowed while waiting for a rule.
            action = ComposeAction(commit_text=text[0], consumed=True, stop_timer=True)

        for i, symbol in enumerate(text[used:], start=used):
            previous = action.commit_text or ""
            action = self.process_key(*EVENTS[symbol])
            previous += action.commit_text or ""
            if not action.consumed and i < len(text) - 1:
                previous += symbol
            action = replace(action, commit_text=previous or None)
        return action

    def process_key(
        self, key: str, shift: bool = False, ctrl: bool = False,
        alt: bool = False, meta: bool = False,
    ) -> ComposeAction:
        if not self._rules or ctrl or alt or meta or not isinstance(key, str):
            return self._standard_key(key, shift, ctrl, alt, meta)

        symbol = KEYS.get((key, shift))
        if self._rule_buffer:
            if not shift and key == self._break_key:
                return self.commit_pending()
            if symbol is None:
                prefix = self.commit_pending().commit_text or ""
                action = self._standard_key(key, shift)
                return replace(action, commit_text=(prefix + (action.commit_text or "")) or None)
            candidate = self._rule_buffer + symbol
            if candidate not in self._prefixes:
                return self._replay(candidate)
        elif symbol in self._prefixes and not self._extends_syllable(key, shift):
            candidate = symbol
        else:
            return self._standard_key(key, shift)

        previous = None
        if not self._rule_buffer and self.has_pending:
            previous = self.commit_pending().commit_text
        # A shallow copy shares the read-only tries. Replay resets transient
        # state, so showing the fallback never commits text to the application.
        preview = copy(self)
        action = preview._replay(candidate)
        self._pending_char = (action.commit_text or "") + (preview._finalize_pending_text() or "")
        if not action.consumed:
            self._pending_char += candidate[-1]
        self._rule_buffer = candidate
        self._mode = ComposeMode.PENDING_RULE
        return ComposeAction(commit_text=previous, preedit_text=self._pending_char,
                             consumed=True, restart_timer=True)

    def _standard_key(
        self,
        key: str,
        shift: bool = False,
        ctrl: bool = False,
        alt: bool = False,
        meta: bool = False,
    ) -> ComposeAction:
        """Process a key event and return the appropriate ComposeAction."""
        # 1. Shortcuts with modifiers (Ctrl, Alt, Meta) commit pending and pass through
        if ctrl or alt or meta:
            if self._mode != ComposeMode.IDLE:
                commit = self._finalize_pending_text()
                self._reset_state()
                return ComposeAction(
                    commit_text=commit,
                    preedit_text=None,
                    stop_timer=True,
                    consumed=False,
                )
            return ComposeAction(consumed=False)

        # 2. Key must be recognized in ALLOWED_KEYS
        if not isinstance(key, str) or key not in ALLOWED_KEYS:
            if self._mode != ComposeMode.IDLE:
                commit = self._finalize_pending_text()
                self._reset_state()
                return ComposeAction(
                    commit_text=commit,
                    preedit_text=None,
                    stop_timer=True,
                    consumed=False,
                )
            return ComposeAction(consumed=False)

        # 3. If currently inside an active vowel sequence, try to extend it
        if self._seq_node is not None:
            if self._mode == ComposeMode.PENDING_VOWEL and self._active_standalone_layer is not None:
                layer_ok = ("shift" if shift else "normal") == self._active_standalone_layer
            else:
                layer_ok = not shift
            if layer_ok and self._seq_node is self._family_u and key == self._break_key:
                # bu'a keeps the two syllables separate.
                return self.commit_pending()
            if layer_ok and (key in self._seq_node.children):
                node = self._seq_node.children[key]
                self._seq_node = node
                self._typed_seq.append(key)
                if node.form is not None:
                    self._last_complete_form = node.form
                    self._last_complete_len = len(self._typed_seq)
                    if self._mode == ComposeMode.PENDING_CONSONANT and self._current_family is not None:
                        self._pending_char = self._current_family[node.form - 1]
                    else:
                        self._pending_char = self._get_standalone_char(
                            node.form, self._active_standalone_layer
                        )
                return ComposeAction(
                    commit_text=None,
                    preedit_text=self._pending_char or None,
                    restart_timer=True,
                    consumed=True,
                )

            # Sequence cannot grow with this key: finalize and re-process key in IDLE
            commit_prefix = self._finalize_pending_text() or ""
            self._reset_state()
            next_act = self.process_key(key, shift=shift, ctrl=ctrl, alt=alt, meta=meta)
            combined = commit_prefix + (next_act.commit_text or "")
            return ComposeAction(
                commit_text=combined if combined else None,
                preedit_text=next_act.preedit_text,
                restart_timer=next_act.restart_timer,
                stop_timer=next_act.stop_timer,
                consumed=next_act.consumed,
            )

        # 4. Break key: if a consonant is pending, commit it alone and swallow the key
        if (
            self._break_key is not None
            and not shift
            and key == self._break_key
            and self._mode == ComposeMode.PENDING_CONSONANT
        ):
            commit = self._finalize_pending_text()
            self._reset_state()
            return ComposeAction(
                commit_text=commit,
                preedit_text=None,
                stop_timer=True,
                consumed=True,
            )

        # 4.5. Consonant sequence extension (while unvocalized consonant is pending)
        if (
            self._mode == ComposeMode.PENDING_CONSONANT
            and self._seq_node is None
            and self._cseq_node is not None
            and not shift
            and key in self._cseq_node.children
        ):
            cnode = self._cseq_node.children[key]
            self._cseq_node = cnode
            if cnode.target_family is not None:
                self._current_family = cnode.target_family
                self._pending_char = cnode.target_family[5]
            return ComposeAction(
                commit_text=None,
                preedit_text=self._pending_char,
                restart_timer=True,
                consumed=True,
            )

        # 5. Resolve key mapping in active layer (at trie root: IDLE or unvocalized PENDING_CONSONANT)
        families = self._shift_families if shift else self._base_families
        direct = self._shift_direct if shift else self._base_direct

        consonant_family = families.get(key)
        direct_char = direct.get(key)

        # 6. Handle Consonant Family key press
        if consonant_family is not None:
            new_pending = consonant_family[5]
            commit = self._pending_char if self._mode != ComposeMode.IDLE else None
            self._mode = ComposeMode.PENDING_CONSONANT
            self._current_family = consonant_family
            self._pending_char = new_pending
            self._cseq_node = self._cseq_root.children.get(key) if not shift else None
            self._seq_node = None
            self._typed_seq = []
            self._last_complete_form = None
            self._last_complete_len = 0
            return ComposeAction(
                commit_text=commit,
                preedit_text=new_pending,
                restart_timer=True,
                consumed=True,
            )

        # 6.5. Standalone vowel family tables (when IDLE, before direct fallback)
        if self._mode == ComposeMode.IDLE:
            st_layer = "shift" if shift else "normal"
            st_root = self._standalone_tries.get(st_layer)
            if st_root is not None and key in st_root.children:
                node = st_root.children[key]
                self._mode = ComposeMode.PENDING_VOWEL
                self._current_family = None
                self._active_standalone_layer = st_layer
                self._seq_node = node
                self._typed_seq = [key]
                if node.form is not None:
                    self._last_complete_form = node.form
                    self._last_complete_len = 1
                    self._pending_char = self._get_standalone_char(node.form, st_layer)
                else:
                    self._last_complete_form = None
                    self._last_complete_len = 0
                    self._pending_char = ""
                return ComposeAction(
                    commit_text=None,
                    preedit_text=self._pending_char or None,
                    restart_timer=True,
                    consumed=True,
                )

        # 6. Handle Direct Entry key press (punctuation, digits, Shift+E)
        if direct_char is not None:
            if self._mode == ComposeMode.IDLE:
                return ComposeAction(
                    commit_text=direct_char,
                    preedit_text=None,
                    stop_timer=True,
                    consumed=True,
                )
            commit = (self._pending_char or "") + direct_char
            self._reset_state()
            return ComposeAction(
                commit_text=commit,
                preedit_text=None,
                stop_timer=True,
                consumed=True,
            )

        # 7. Handle start of a Vowel Sequence
        if (not shift) and (key in self._seq_root.children):
            node = self._seq_root.children[key]
            if self._mode == ComposeMode.IDLE:
                self._mode = ComposeMode.PENDING_VOWEL
                self._current_family = None
                self._seq_node = node
                self._typed_seq = [key]
                if node.form is not None:
                    self._last_complete_form = node.form
                    self._last_complete_len = 1
                    self._pending_char = self._get_standalone_char(node.form)
                else:
                    self._last_complete_form = None
                    self._last_complete_len = 0
                    self._pending_char = ""
                return ComposeAction(
                    commit_text=None,
                    preedit_text=self._pending_char or None,
                    restart_timer=True,
                    consumed=True,
                )

            if self._mode == ComposeMode.PENDING_CONSONANT and self._current_family is not None:
                if key == "KEY_U" and self._family_u is not None and len(self._current_family) == 8:
                    node = self._family_u
                self._seq_node = node
                self._typed_seq = [key]
                if node.form is not None:
                    self._last_complete_form = node.form
                    self._last_complete_len = 1
                    self._pending_char = self._current_family[node.form - 1]
                else:
                    self._last_complete_form = None
                    self._last_complete_len = 0
                return ComposeAction(
                    commit_text=None,
                    preedit_text=self._pending_char,
                    restart_timer=True,
                    consumed=True,
                )

        # 8. Unmapped / Passthrough key
        if self._mode != ComposeMode.IDLE:
            commit = self._finalize_pending_text()
            self._reset_state()
            return ComposeAction(
                commit_text=commit,
                preedit_text=None,
                stop_timer=True,
                consumed=False,
            )

        return ComposeAction(consumed=False)

    def _get_standalone_char(self, order: int, layer: str | None = None) -> str:
        idx = order - 1
        if layer is not None and layer in self._standalone_families:
            fam = self._standalone_families[layer]
            if 0 <= idx < len(fam):
                return fam[idx]
        if 0 <= idx < len(self._standalone_vowels):
            return self._standalone_vowels[idx]
        return ""

    def resolve(
        self,
        key: str | Any,
        shift: bool | Any = False,
        ctrl: bool | Any = False,
        alt: bool | Any = False,
        meta: bool | Any = False,
    ) -> str | None:
        """Backward-compatible resolve matching MappingEngine interface."""
        if ctrl or alt or meta:
            return None
        if not isinstance(key, str) or key not in ALLOWED_KEYS:
            return None

        direct = self._shift_direct if shift else self._base_direct
        if key in direct:
            return direct[key]

        families = self._shift_families if shift else self._base_families
        if key in families:
            return families[key][5]

        if not shift and key in self._seq_root.children:
            node = self._seq_root.children[key]
            if node.form is not None:
                return self._get_standalone_char(node.form)

        return None
