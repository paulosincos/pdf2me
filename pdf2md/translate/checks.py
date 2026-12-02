"""Automatic checks of one translated segment (README.md, "Glossary and translation").

Each check returns a problem description (in Portuguese, it goes to the model
on the retry and to the report) or nothing. A segment that still fails after
the retry stays in English.
"""

from __future__ import annotations

import re
from collections import Counter

from ..glossary.sources import anchors
from .lookup import Hit, present
from .protect import strip_tags, tags


def check(source: str, translation: str, hits: list[Hit], p: dict) -> list[str]:
    problems = []
    if tags(source) != tags(translation):
        missing = tags(source) - tags(translation)
        extra = tags(translation) - tags(source)
        problems.append("tags differ from the original"
                        + (f" (missing {', '.join(missing)})" if missing else "")
                        + (f" (extra {', '.join(extra)})" if extra else ""))
    a, b = anchors(strip_tags(source)), anchors(_centuries(strip_tags(translation)))
    if a != b:
        miss = a - b
        more = b - a
        problems.append("numbers/dice differ from the original"
                        + (f": missing {', '.join(miss)}" if miss else "")
                        + (f"; extra {', '.join(more)}" if more else ""))
    for h in hits:
        if not h.enforced:
            continue
        options = h.term.options()
        if h.term.status == "keep":
            options = [h.term.en]
        options += [pt for _, pt in h.term.variant_pairs()]
        if not present(translation, options):
            problems.append(f"the term '{h.term.en}' must be translated as '{options[0]}'")
    english = english_words(strip_tags(translation), hits, p["english_words"])
    if english >= p["max_english_words"]:
        problems.append(f"English text left ({english} words like 'the', 'of', 'and')")
    src_words = len(strip_tags(source).split())
    if src_words >= p["length_min_words"]:
        ratio = len(strip_tags(translation)) / max(1, len(strip_tags(source)))
        if ratio < p["length_ratio_min"]:
            problems.append(f"translation too short ({ratio:.2f} of the original): looks like a summary or omission")
        elif ratio > p["length_ratio_max"]:
            problems.append(f"translation too long ({ratio:.2f} of the original): looks like an addition")
    if src_words >= 3 and strip_tags(source).strip() == strip_tags(translation).strip() \
            and not only_names(strip_tags(source)):
        problems.append("the text came back untranslated")
    return problems


def only_names(text: str) -> bool:
    """Index entry: names and page numbers only ("Jesse James 180", "Colorado
    Springs 10"): coming back unchanged is right. Needs a number: a heading in
    title case ("Area Effect Attacks") is not a name and stays in the report."""
    return bool(re.search(r"\d", text)) and \
        not any(len(w) >= 3 and w[0].islower() for w in re.findall(r"[^\W\d_]+", text))


RE_CENTURY =re.compile(r"\b(s[ée]culos?)\s+([IVXLC]+)\b")
ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100}


def _roman(value: str) -> int:
    total = 0
    for k, c in enumerate(value):
        v = ROMAN[c]
        total += -v if k + 1 < len(value) and ROMAN[value[k + 1]] > v else v
    return total


def _centuries(text: str) -> str:
    """"século XVIII" -> "século 18": the EN text has "18th century"."""
    return RE_CENTURY.sub(lambda m: f"{m.group(1)} {_roman(m.group(2))}", text)


def english_words(text: str, hits: list[Hit], words: list[str]) -> int:
    """Common English words left in a translation, outside "keep" terms."""
    keep = " ".join(h.term.en for h in hits if h.term.status == "keep")
    for k in keep.split():
        text = text.replace(k, " ")
    count = Counter(w.lower() for w in re.findall(r"[A-Za-z']+", text))
    return sum(count[w] for w in words)


__all__ = ["check", "english_words"]
