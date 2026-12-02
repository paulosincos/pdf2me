"""Sequence alignment of the sections of two editions (EN x PT).

The editions are not the same book (different publishers, revisions, extra
boxes): the alignment allows gaps on both sides and never forces a pair. A pair
is scored by signals that do not depend on translating the heading:

- same heading level;
- similar relative position in the book (page drift is tolerated);
- shared anchors in the text below (dice, modifiers, numbers);
- plausible length ratio of the text below;
- headings already in the glossary (manual rows or pairs found earlier);
- cognates ("Combat" x "Combate").

Every weight and limit is a parameter (``services.glossary``, README.md, "Glossary and translation").
"""

from __future__ import annotations

import difflib
import math
from collections import Counter
from dataclasses import dataclass

from ..text import normalize
from .sources import Section, anchors, word_count


@dataclass
class Pair:
    en: Section | None
    pt: Section | None
    score: float = 0.0
    how: str = "sequence"      # "sequence" | "list"
    detail: str = ""           # the signals behind the score (for the report)

    @property
    def matched(self) -> bool:
        return self.en is not None and self.pt is not None


def weighted_jaccard(a: Counter, b: Counter) -> float:
    keys = set(a) | set(b)
    if not keys:
        return 0.0
    inter = sum(min(a[k], b[k]) for k in keys)
    union = sum(max(a[k], b[k]) for k in keys)
    return inter / union


def cognate(en: str, pt: str) -> float:
    a, b = normalize(en), normalize(pt)
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


class Scorer:
    """Score of a candidate pair. ``known`` maps the key of an EN heading to the
    normalized PT translations already known (glossary)."""

    def __init__(self, en: list[Section], pt: list[Section], p: dict, known=None):
        self.p = p
        self.known = known or {}
        self.en_rel = _relative(en)
        self.pt_rel = _relative(pt)
        self.en_anchors = [anchors(s.body) for s in en]
        self.pt_anchors = [anchors(s.body) for s in pt]
        self.en_words = [word_count(s.body) for s in en]
        self.pt_words = [word_count(s.body) for s in pt]

    def drift(self, e: Section, t: Section) -> float:
        return abs(self.en_rel[e.index] - self.pt_rel[t.index])

    def anchor_agreement(self, e: Section, t: Section) -> float | None:
        a, b = self.en_anchors[e.index], self.pt_anchors[t.index]
        if sum(a.values()) < self.p["min_anchors"] or sum(b.values()) < self.p["min_anchors"]:
            return None
        return weighted_jaccard(a, b)

    def length_ok(self, e: Section, t: Section) -> bool | None:
        we, wt = self.en_words[e.index], self.pt_words[t.index]
        if min(we, wt) < self.p["min_words_for_length"]:
            return None
        return self.p["length_ratio_min"] <= wt / we <= self.p["length_ratio_max"]

    def known_title(self, e: Section, t: Section) -> bool | None:
        options = self.known.get(normalize(e.name))
        if not options:
            return None
        return normalize(t.name) in options

    def score(self, e: Section, t: Section, *, use_position: bool = True) -> tuple[float, str]:
        p, parts, s = self.p, [], 0.0
        if use_position:
            if e.level == t.level:
                s += p["level_weight"]
            elif abs(e.level - t.level) > 1:
                s -= p["level_weight"]
            d = self.drift(e, t)
            s -= d * p["drift_weight"]
            parts.append(f"drift {d:.3f}")
        agree = self.anchor_agreement(e, t)
        if agree is not None:
            s += p["anchor_weight"] * (2 * agree - 1)
            parts.append(f"anchors {agree:.2f}")
        length = self.length_ok(e, t)
        if length is not None:
            s += p["length_weight"] if length else -p["length_weight"]
            if not length:
                parts.append("length differs")
        known = self.known_title(e, t)
        if known is not None:
            s += p["known_weight"] if known else -p["known_weight"]
            parts.append("known heading" if known else "known heading with another translation")
        cog = cognate(e.name, t.name)
        if cog >= p["cognate_min"]:
            s += p["cognate_weight"]
            parts.append(f"cognate {cog:.2f}")
        return s, ", ".join(parts)


def _relative(sections: list[Section]) -> list[float]:
    """Position of each section in the book, 0..1: by page when known (the
    first and last pages with headings), by order otherwise."""
    pages = [s.page for s in sections if s.page is not None]
    n = max(1, len(sections) - 1)
    if not pages:
        return [s.index / n for s in sections]
    lo, hi = min(pages), max(pages)
    span = max(1, hi - lo)
    out, last = [], lo
    for s in sections:
        if s.page is not None:
            last = s.page
        out.append((last - lo) / span)
    return out


def align(en: list[Section], pt: list[Section], scorer: Scorer) -> list[Pair]:
    """Needleman-Wunsch with a gap penalty. Cells farther apart than
    ``max_drift`` are not considered (band), which keeps it fast and keeps a
    section from jumping to the other end of the book."""
    p = scorer.p
    gap, band = p["gap_penalty"], p["max_drift"]
    n, m = len(en), len(pt)
    neg = -1e18
    D = [[neg] * (m + 1) for _ in range(n + 1)]
    B = [[0] * (m + 1) for _ in range(n + 1)]
    D[0][0] = 0.0
    for i in range(1, n + 1):
        D[i][0], B[i][0] = D[i - 1][0] + gap, 1
    for j in range(1, m + 1):
        D[0][j], B[0][j] = D[0][j - 1] + gap, 2
    cache: dict[tuple[int, int], tuple[float, str]] = {}
    for i in range(1, n + 1):
        e = en[i - 1]
        for j in range(1, m + 1):
            t = pt[j - 1]
            best, how = D[i - 1][j] + gap, 1
            if D[i][j - 1] + gap > best:
                best, how = D[i][j - 1] + gap, 2
            if scorer.drift(e, t) <= band:
                sc, detail = scorer.score(e, t)
                cache[(i, j)] = (sc, detail)
                if D[i - 1][j - 1] + sc > best:
                    best, how = D[i - 1][j - 1] + sc, 0
            D[i][j], B[i][j] = best, how
    pairs: list[Pair] = []
    i, j = n, m
    while i or j:
        how = B[i][j] if i and j else (1 if i else 2)
        if how == 0:
            sc, detail = cache[(i, j)]
            pairs.append(Pair(en[i - 1], pt[j - 1], sc, "sequence", detail))
            i, j = i - 1, j - 1
        elif how == 1:
            pairs.append(Pair(en[i - 1], None))
            i -= 1
        else:
            pairs.append(Pair(None, pt[j - 1]))
            j -= 1
    pairs.reverse()
    return pairs


def monotone_chain(pairs: list[Pair]) -> list[Pair]:
    """The pairs that keep the book order on both sides, with the highest total
    score (weighted longest increasing subsequence). Pairs matched by content
    may cross each other (alphabetical lists); only the chain bounds the gaps."""
    ps = sorted((p for p in pairs if p.matched), key=lambda p: p.en.index)
    if not ps:
        return []
    best = [max(p.score, 0.01) for p in ps]
    prev = [-1] * len(ps)
    for k, p in enumerate(ps):
        for j in range(k):
            if ps[j].pt.index < p.pt.index and best[j] + max(p.score, 0.01) > best[k]:
                best[k], prev[k] = best[j] + max(p.score, 0.01), j
    k = max(range(len(ps)), key=lambda x: best[x])
    chain = []
    while k != -1:
        chain.append(ps[k])
        k = prev[k]
    return chain[::-1]


def fill_gaps(en: list[Section], pt: list[Section], fixed: list[Pair], scorer: Scorer) -> list[Pair]:
    """Pairs for the sections left between consecutive pairs of the chain of
    ``fixed``: one section on each side is paired by elimination; more go to
    the sequence alignment, restricted to that gap."""
    used_en = {p.en.index for p in fixed}
    used_pt = {p.pt.index for p in fixed}
    chain = monotone_chain(fixed)
    bounds = [(-1, -1)] + [(p.en.index, p.pt.index) for p in chain] + [(len(en), len(pt))]
    out: list[Pair] = []
    for (a_en, a_pt), (b_en, b_pt) in zip(bounds, bounds[1:]):
        gap_en = [s for s in en[a_en + 1:b_en] if s.index not in used_en]
        gap_pt = [s for s in pt[a_pt + 1:b_pt] if s.index not in used_pt]
        if len(gap_en) == 1 and len(gap_pt) == 1:
            sc, detail = scorer.score(gap_en[0], gap_pt[0])
            out.append(Pair(gap_en[0], gap_pt[0], sc, "elimination", detail))
        elif gap_en and gap_pt:
            out.extend(align(gap_en, gap_pt, scorer))
        else:
            out.extend(Pair(s, None) for s in gap_en)
            out.extend(Pair(None, s) for s in gap_pt)
    return out


def align_books(en: list[Section], pt: list[Section], scorer: Scorer, matcher=None) -> list[Pair]:
    """Content matching first (any order), then the gaps of its monotone chain."""
    if matcher is None:
        from .content import ContentMatcher
        matcher = ContentMatcher(en, pt, scorer, scorer.p)
    content = matcher.run()
    pairs = content + fill_gaps(en, pt, content, scorer)

    def order(pair):
        return (pair.en.index, 0) if pair.en is not None else (pair.pt.index, 1)
    return sorted(pairs, key=order)


def confidence(score: float, p: dict) -> float:
    """0..1 from the pair score (logistic around ``official_score``)."""
    return 1 / (1 + math.exp(-(score - p["official_score"]) * 2))


__all__ = ["Pair", "Scorer", "align", "confidence", "weighted_jaccard", "cognate"]
