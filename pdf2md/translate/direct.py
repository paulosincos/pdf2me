"""Translation without the model: a segment made only of glossary terms,
numbers, dice and punctuation ("Attributes: Agility d6, Smarts d10",
"Pace: 6; Parry: 4; Toughness: 5", a heading already in the glossary).

Conservative: any other word (outside a short list of connectors) sends the
segment to the model; a plural with no variant in the glossary too (the
plural of the PT term is not guessed).
"""

from __future__ import annotations

import re

from .lookup import Hit

RE_FILLER = re.compile(r"^[\s\d.,;:()\[\]/+\-−–—=%×x*'\"“”‘’!?&#|]*$")
RE_DICE = re.compile(r"\b\d*d\d+\b", re.IGNORECASE)
RE_TAGS = re.compile(r"</?(?:b|i|a\d+)>|<x\d+/>")


def translate_direct(text: str, hits: list[Hit], connectors: dict[str, str]) -> str | None:
    if not hits:
        return None
    out, pos = [], 0
    for k, h in enumerate(hits):
        gap = text[pos:h.start]
        # two terms with only spaces between them make a new expression ("Ghoul
        # Burrow Complications" is not "Carniçal Cavar Contratempos"): model
        if k and not re.search(r"[^\s]", RE_TAGS.sub("", gap)):
            return None
        mapped = _filler(gap, connectors)
        if mapped is None:
            return None
        out.append(mapped)
        pt = _pt(h)
        if pt is None:
            return None
        out.append(pt)
        pos = h.end
    tail = _filler(text[pos:], connectors)
    if tail is None:
        return None
    out.append(tail)
    return "".join(out)


def _pt(hit: Hit) -> str | None:
    term = hit.term
    if hit.variant_pt:
        return hit.variant_pt
    options = term.options()
    if len(options) != 1:
        return None
    if not hit.plural:
        return options[0]
    for en, pt in term.variant_pairs():
        if en.lower() in (term.en.lower() + "s", term.en.lower() + "es"):
            return pt
    return None


def _filler(gap: str, connectors: dict[str, str]) -> str | None:
    """The text between two terms, if it has no word to translate (connectors
    are replaced)."""
    cleaned = RE_TAGS.sub("", RE_DICE.sub("", gap))
    words = re.findall(r"[^\W\d_]+", cleaned)
    if not words:
        return gap if RE_FILLER.match(cleaned) else None
    out = gap
    for w in words:
        if w.lower() not in connectors:
            return None
    for w in set(words):
        out = re.sub(rf"\b{re.escape(w)}\b", connectors[w.lower()], out)
    return out


__all__ = ["translate_direct"]
