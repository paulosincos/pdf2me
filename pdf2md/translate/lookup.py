"""Glossary terms found in an English text.

Game terms are capitalised in the books ("the Agility die", "a Benny"), so a
term matches with its own capitalisation or in capitals, never in lowercase
("fear" in a sentence is not the Fear power). Longest terms first ("Arcane
Background (Miracles)" before "Arcane Background"), no overlaps; an English
plural (+s/+es) also matches.

A match is *enforced* (the checks require its translation) unless it is a
one-word term at the start of a sentence: there the capital proves nothing
("Quick thinking saved them" is not the Quick Edge), so it is only a hint.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..glossary.table import Term
from ..text import normalize

USABLE = ("official", "reviewed", "keep")


@dataclass
class Hit:
    term: Term
    start: int
    end: int
    enforced: bool
    plural: bool = False      # English plural not in the variants (+s/+es)
    variant_pt: str = ""      # matched a variant: its translation ("Marshals" = "Delegados")


class Glossary:
    def __init__(self, terms: list[Term], include_proposed: bool = False):
        usable = USABLE + (("proposed",) if include_proposed else ())
        self.terms = [t for t in terms if t.status in usable and t.en.strip() and t.pt.strip()]
        # one regex per term would be slow: group by first word
        self._by_first: dict[str, list[tuple[Term, re.Pattern, str, int]]] = {}
        for t in self.terms:
            forms = [(t.en, "")] + t.variant_pairs()
            for en, variant_pt in forms:
                words = en.split()
                if not words:
                    continue
                body = r"\s+".join(re.escape(w) for w in words)
                if len(words) > 1 and words[0] == "The":      # "the Agency" in a sentence
                    body = "[Tt]he" + body[3:]
                upper = r"\s+".join(re.escape(w.upper()) for w in words)
                pattern = re.compile(rf"(?<![\w'’-])(?:{body})((?:e?s)?)(?![\w'’])")
                caps = re.compile(rf"(?<![\w'’-])(?:{upper})((?:E?S)?)(?![\w'’])")
                key = words[0].lower()
                for p in (pattern, caps):
                    self._by_first.setdefault(key, []).append((t, p, variant_pt, len(en)))

    def find(self, text: str) -> list[Hit]:
        hits: list[Hit] = []
        taken = [False] * len(text)
        keys = set()
        for w in re.findall(r"[\w'’-]+", text):
            w = w.lower()
            keys.add(w)
            for end in ("es", "s"):          # "Marshals" also looks for "Marshal..."
                if w.endswith(end) and len(w) > len(end) + 2:
                    keys.add(w[:-len(end)])
        candidates = [c for k in keys for c in self._by_first.get(k, [])]
        candidates.sort(key=lambda c: -c[3])  # longest form first (variants included)
        for term, pattern, variant_pt, _ in candidates:
            for m in pattern.finditer(text):
                if any(taken[m.start():m.end()]):
                    continue
                for k in range(m.start(), m.end()):
                    taken[k] = True
                single = len(term.en.split()) == 1
                enforced = not (single and _sentence_start(text, m.start()))
                plural = bool(m.group(1)) and not variant_pt
                hits.append(Hit(term, m.start(), m.end(), enforced, plural, variant_pt))
        return sorted(hits, key=lambda h: h.start)


def _sentence_start(text: str, pos: int) -> bool:
    before = text[:pos].rstrip(" \t\"'“‘(*")
    return not before or before[-1] in ".!?:;\n" or before.endswith(("<b>", "<i>"))


PT_ARTICLES = ("o", "a", "os", "as")


def present(translation: str, options: list[str]) -> bool:
    """Is one of the PT options in the translation? Tolerates inflection of
    each word (gender/plural: up to 3 letters at the end, "Aprimorado" x
    "Aprimoradas"), case and a leading article ("A Agência" x "da Agência")."""
    words = normalize(translation).split()
    for option in options:
        target = normalize(option).split()
        if len(target) > 1 and target[0] in PT_ARTICLES:
            target = target[1:]
        if not target:
            continue
        n = len(target)
        for k in range(len(words) - n + 1):
            if all(_same_word(w, t) for w, t in zip(words[k:k + n], target)):
                return True
    return False


def _same_word(a: str, b: str) -> bool:
    if a == b:
        return True
    short, long_ = sorted((a, b), key=len)
    if len(short) < 3:
        return False
    stem = short[:-1] if len(short) > 4 else short     # "aprimorado" x "aprimorada"
    return long_.startswith(stem) and len(long_) - len(stem) <= 3


__all__ = ["Glossary", "Hit", "present", "USABLE"]
