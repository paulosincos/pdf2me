"""Text helpers shared by steps."""

from __future__ import annotations

import difflib
import re
import unicodedata

BOX_MARK = "⟦Q{}⟧"                         # marks text of floating box n; removed on output
RE_BOX_MARK = re.compile("⟦Q(\\d+)⟧")


def normalize(text: str) -> str:
    """Lowercase, no accents, only letters/digits separated by one space."""
    text = RE_BOX_MARK.sub("", text)
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def compact(text: str) -> str:
    """normalize() without any space (tolerates hyphenation and line breaks)."""
    return normalize(text).replace(" ", "")


def compact_map(text: str) -> tuple[str, list[int]]:
    """compact(text) and, for each of its characters, the index in ``text`` of
    the character it came from (to edit the original at a compact position).
    Built char by char; returns ("", []) if that differs from compact(text)."""
    out, index = [], []
    for k, c in enumerate(text):
        for ch in compact(c):
            out.append(ch)
            index.append(k)
    joined = "".join(out)
    return (joined, index) if joined == compact(text) else ("", [])


_RE_TRAILING_STATS =re.compile(r"(\s+[\d/]+(\s*\(\d+\))?)+\s*$")


def similar(a: str, b: str) -> bool:
    """Same title? Tolerates plural, prefix of a longer title, level/values at the
    end ("ABYKOS 4 (12)" x "Abykos") and small spelling differences."""
    a = _RE_TRAILING_STATS.sub("", RE_BOX_MARK.sub("", a))
    b = _RE_TRAILING_STATS.sub("", RE_BOX_MARK.sub("", b))
    na, nb = normalize(a), normalize(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    short, long_ = sorted((na, nb), key=len)
    # "Androide" x "Androides" yes; "Golden" x "Golden City Brewery" no
    if len(short) >= 6 and long_.startswith(short) and len(short) >= 0.6 * len(long_):
        return True
    # "de Liderança" (bookmark) x "Vantagens De Liderança" (printed title)
    if len(short) >= 5 and long_.endswith(" " + short):
        return True
    return difflib.SequenceMatcher(None, na, nb).ratio() >= 0.88
