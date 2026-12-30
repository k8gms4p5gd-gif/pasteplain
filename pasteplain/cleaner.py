"""Core cleaning logic for pasteplain.

The module uses only the standard library. ``clean_text`` is the function
most callers need; everything else is exported for reports and tests.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Mapping, Tuple

__all__ = ["CATEGORY_ORDER", "CleanResult", "clean_text"]

# Order used in reports and in the JSON output.
CATEGORY_ORDER: Tuple[str, ...] = (
    "quotes",
    "dashes",
    "spaces",
    "invisible",
    "bidi",
    "ellipsis",
    "control",
    "forms",
)

# Characters that rich text editors and chat UIs like to swap in.
_QUOTE_MAP: Dict[str, str] = {
    "\u2018": "'",  # left single quotation mark
    "\u2019": "'",  # right single quotation mark
    "\u201a": "'",  # single low-9 quotation mark
    "\u201b": "'",  # single high-reversed-9 quotation mark
    "\u2032": "'",  # prime
    "\u201c": '"',  # left double quotation mark
    "\u201d": '"',  # right double quotation mark
    "\u201e": '"',  # double low-9 quotation mark
    "\u201f": '"',  # double high-reversed-9 quotation mark
    "\u2033": '"',  # double prime
}

# Em dash and horizontal bar usually come from "--" being auto-formatted,
# so they turn back into "--" by default.
_DASH_DOUBLE: Dict[str, str] = {
    "\u2014": "--",  # em dash
    "\u2015": "--",  # horizontal bar
}

_DASH_SINGLE: Dict[str, str] = {
    "\u2014": "-",
    "\u2015": "-",
}

_DASH_ALWAYS: Dict[str, str] = {
    "\u2010": "-",  # hyphen
    "\u2011": "-",  # non-breaking hyphen
    "\u2012": "-",  # figure dash
    "\u2013": "-",  # en dash
    "\u2212": "-",  # minus sign
    "\u2043": "-",  # hyphen bullet
}

# Every Unicode space separator except U+0020, which is already plain.
SPACE_CHARS: Tuple[str, ...] = (
    "\u00a0",
    "\u1680",
    "\u2000",
    "\u2001",
    "\u2002",
    "\u2003",
    "\u2004",
    "\u2005",
    "\u2006",
    "\u2007",
    "\u2008",
    "\u2009",
    "\u200a",
    "\u202f",
    "\u205f",
    "\u3000",
)

# Invisible characters with no useful place in code or plain text.
INVISIBLE_CHARS: Tuple[str, ...] = (
    "\u00ad",  # soft hyphen
    "\u180e",  # Mongolian vowel separator
    "\u200b",  # zero-width space
    "\u2060",  # word joiner
    "\ufeff",  # byte order mark / zero-width no-break space
)

# Zero-width joiners are invisible too, but they are legitimate in emoji
# sequences and in several writing systems, so they can be kept.
JOINER_CHARS: Tuple[str, ...] = (
    "\u200c",  # zero-width non-joiner
    "\u200d",  # zero-width joiner
)

# Bidirectional controls can make source code read differently from what a
# compiler or terminal sees (Trojan Source, CVE-2021-42574).
BIDI_CHARS: Tuple[str, ...] = (
    "\u061c",  # Arabic letter mark
    "\u200e",  # left-to-right mark
    "\u200f",  # right-to-left mark
    "\u202a",  # left-to-right embedding
    "\u202b",  # right-to-left embedding
    "\u202c",  # pop directional formatting
    "\u202d",  # left-to-right override
    "\u202e",  # right-to-left override
    "\u2066",  # left-to-right isolate
    "\u2067",  # right-to-left isolate
    "\u2068",  # first strong isolate
    "\u2069",  # pop directional isolate
)

ELLIPSIS_CHAR = "\u2026"

# Full-width ASCII characters and Latin ligatures.
_FORM_MAP: Dict[str, str] = {
    **{chr(code): chr(code - 0xFEE0) for code in range(0xFF01, 0xFF5F)},
    "\ufb00": "ff",
    "\ufb01": "fi",
    "\ufb02": "fl",
    "\ufb03": "ffi",
    "\ufb04": "ffl",
    "\ufb05": "st",
    "\ufb06": "st",
}

# C0 controls other than tab, line feed and carriage return, plus DEL.
CONTROL_CHARS: Tuple[str, ...] = tuple(
    chr(code)
    for code in list(range(0x00, 0x20)) + [0x7F]
    if chr(code) not in ("\t", "\n", "\r")
)


@dataclass(frozen=True)
class CleanResult:
    """Outcome of cleaning a piece of text."""

    text: str
    counts: Mapping[str, int]
    original_length: int

    @property
    def changed(self) -> bool:
        return bool(self.counts)

    @property
    def total(self) -> int:
        return sum(self.counts.values())

    @property
    def dangerous(self) -> bool:
        """True when bidirectional or other control characters were removed."""
        return bool(self.counts.get("bidi") or self.counts.get("control"))

    @property
    def hidden(self) -> int:
        return self.counts.get("bidi", 0) + self.counts.get("control", 0)

    def summary(self) -> str:
        """Short human readable summary, e.g. ``3 fixes (quotes 2, dashes 1)``."""
        if not self.counts:
            return "clean"
        parts = ", ".join(
            f"{name} {self.counts[name]}"
            for name in CATEGORY_ORDER
            if name in self.counts
        )
        noun = "fix" if self.total == 1 else "fixes"
        return f"{self.total} {noun} ({parts})"


_MAP_CACHE: Dict[Tuple[str, bool], Dict[str, Tuple[str, str]]] = {}


def _replacement_map(em_dash: str, keep_joiners: bool) -> Dict[str, Tuple[str, str]]:
    key = (em_dash, keep_joiners)
    cached = _MAP_CACHE.get(key)
    if cached is not None:
        return cached
    table: Dict[str, Tuple[str, str]] = {}
    for ch, replacement in _QUOTE_MAP.items():
        table[ch] = (replacement, "quotes")
    for ch, replacement in _DASH_ALWAYS.items():
        table[ch] = (replacement, "dashes")
    dash_map = _DASH_DOUBLE if em_dash == "double" else _DASH_SINGLE
    for ch, replacement in dash_map.items():
        table[ch] = (replacement, "dashes")
    for ch in SPACE_CHARS:
        table[ch] = (" ", "spaces")
    for ch in INVISIBLE_CHARS:
        table[ch] = ("", "invisible")
    if not keep_joiners:
        for ch in JOINER_CHARS:
            table[ch] = ("", "invisible")
    for ch in BIDI_CHARS:
        table[ch] = ("", "bidi")
    table[ELLIPSIS_CHAR] = ("...", "ellipsis")
    for ch in CONTROL_CHARS:
        table[ch] = ("", "control")
    for ch, replacement in _FORM_MAP.items():
        table[ch] = (replacement, "forms")
    _MAP_CACHE[key] = table
    return table


def clean_text(
    text: str,
    *,
    keep_joiners: bool = False,
    em_dash: str = "double",
) -> CleanResult:
    """Return ``text`` with typographic and invisible characters replaced.

    ``em_dash`` is ``"double"`` (default: em dash and horizontal bar become
    ``--``) or ``"single"`` (they become ``-``). With ``keep_joiners=True``
    the zero-width joiner and non-joiner are left untouched. The function is
    idempotent: cleaning already clean text changes nothing.
    """
    if em_dash not in ("double", "single"):
        raise ValueError("em_dash must be 'double' or 'single'")
    if not isinstance(text, str):
        raise TypeError("text must be str")
    table = _replacement_map(em_dash, keep_joiners)
    out: List[str] = []
    append = out.append
    lookup = table.get
    raw: Dict[str, int] = {}
    for ch in text:
        hit = lookup(ch)
        if hit is None:
            append(ch)
            continue
        replacement, category = hit
        append(replacement)
        raw[category] = raw.get(category, 0) + 1
    if not raw:
        return CleanResult(text=text, counts={}, original_length=len(text))
    counts = {name: raw[name] for name in CATEGORY_ORDER if name in raw}
    return CleanResult(text="".join(out), counts=counts, original_length=len(text))
