"""Matching of sections by content, in any order.

Each edition sorts its lists (Edges, Hindrances, Powers) alphabetically in its
own language, and reorganises some chapters, so the order says little:
"Hard of Hearing" is not next to "Duro de Ouvido". Every EN section is compared
with the PT sections in a window of relative position, by what they contain:

- anchors of the body (dice, modifiers, numbers);
- "Label: value" lines (requirements, power stats);
- the tag in parentheses ("(Minor)" x "(Menor)"), once its translation is learned;
- composition: "Improved Dodge" contains "Dodge", so its pair must contain the
  pair of "Dodge" ("Esquiva Aprimorada" contains "Esquiva");
- plausible length, headings already in the glossary, cognates, small drift.

Matching is greedy and conservative: a pair is accepted only if it is the best
of its row and of its column by at least ``content_min_margin``. Accepted pairs
teach the next round (tags, composition) until nothing changes.
"""

from __future__ import annotations

import re
from collections import Counter

from ..text import normalize
from .align import Pair, Scorer, weighted_jaccard
from .sources import Section, anchors

RE_TAG = re.compile(r"\s*\(([^()]*)\)\s*$")
RE_FIELD = re.compile(r"^\s*[-*]?\s*\**([^:*]{2,40}?)\**\s*:\s*(.+)$")


def split_tag(title: str) -> tuple[str, str]:
    """("Clueless", "Major") from "Clueless (Major)"."""
    m = RE_TAG.search(title)
    if not m:
        return title.strip(), ""
    return title[:m.start()].strip(), m.group(1).strip()


def fields(body: str, max_lines: int = 8) -> list[tuple[str, str]]:
    """The "Label: value" lines at the top of a body (requirements, power stats)."""
    out = []
    for line in body.split("\n")[:max_lines]:
        m = RE_FIELD.match(line)
        if m:
            out.append((m.group(1).strip(), m.group(2).strip()))
    return out


def _same_word(a: str, b: str) -> bool:
    """Equal, or plural/gender ending of up to 2 letters ("armadura" x "armaduras")."""
    if a == b:
        return True
    short, long_ = sorted((a, b), key=len)
    return len(short) >= 4 and long_.startswith(short) and len(long_) - len(short) <= 2


def _contains(words: list[str], part: list[str]) -> bool:
    n = len(part)
    return any(all(_same_word(w, x) for w, x in zip(words[k:k + n], part))
               for k in range(len(words) - n + 1))


def _ngrams(words: list[str]):
    for n in range(1, len(words)):
        for k in range(len(words) - n + 1):
            yield " ".join(words[k:k + n])


class ContentMatcher:
    def __init__(self, en: list[Section], pt: list[Section], scorer: Scorer, p: dict):
        self.en, self.pt, self.scorer, self.p = en, pt, scorer, p
        self.tags: dict[str, Counter] = {}       # learned: EN tag -> Counter(PT tag)
        self.spelling: dict[str, str] = {}       # normalized tag -> as written
        self.pair_of_en: dict[str, str] = {}     # accepted, normalized base titles
        self.pair_of_pt: dict[str, str] = {}
        self.base_en = [normalize(split_tag(s.name)[0]) for s in en]
        self.base_pt = [normalize(split_tag(s.name)[0]) for s in pt]
        self.fields_en = [self._field_anchors(s) for s in en]
        self.fields_pt = [self._field_anchors(s) for s in pt]

    @staticmethod
    def _field_anchors(s: Section):
        f = fields(s.body)
        a = Counter()
        for _, v in f:
            a.update(anchors(v))
        return len(f), a

    # -- signals -------------------------------------------------------------
    def tag_agreement(self, e: Section, t: Section) -> bool | None:
        _, te = split_tag(e.name)
        _, tt = split_tag(t.name)
        if not te and not tt:
            return None
        if bool(te) != bool(tt):
            return False
        learned = self.tags.get(normalize(te))
        if not learned:
            return None
        best, count = learned.most_common(1)[0]
        if count < self.p["tag_min_count"]:
            return None
        return normalize(tt) == best

    def composition(self, e: Section, t: Section) -> int:
        """Number of accepted pairs (a, b) with a inside e and b inside t, each
        covering at least ``composition_min_share`` of the words ("Dodge" in
        "Improved Dodge", "Esquiva" in "Esquiva Aprimorada"). Only positive
        evidence: a part found on one side only proves nothing ("Queda" =
        Falling is inside "Duro na Queda" = Tough as Nails)."""
        we, wt = self.base_en[e.index].split(), self.base_pt[t.index].split()
        if len(we) < 2 or len(wt) < 2:
            return 0
        share = self.p["composition_min_share"]
        score = 0
        for gram in set(_ngrams(we)):
            b = self.pair_of_en.get(gram)
            if b is None or len(gram.split()) < share * len(we):
                continue
            nb = b.split()
            if len(nb) >= share * len(wt) and _contains(wt, nb):
                score += 1
        return score

    def field_agreement(self, e: Section, t: Section) -> float | None:
        (ne, ae), (nt, at) = self.fields_en[e.index], self.fields_pt[t.index]
        if not ne and not nt:
            return None
        if not ne or not nt:
            return 0.0
        shape = min(ne, nt) / max(ne, nt)
        if not ae and not at:
            return shape
        return (shape + weighted_jaccard(ae, at)) / 2

    def score(self, e: Section, t: Section) -> tuple[float, str]:
        p = self.p
        s, detail = self.scorer.score(e, t, use_position=False)
        parts = [detail] if detail else []
        d = self.scorer.drift(e, t)
        s -= d * p["content_drift_weight"]
        if e.level == t.level:
            s += p["content_level_weight"]
        f = self.field_agreement(e, t)
        if f is not None:
            s += p["anchor_weight"] * (2 * f - 1)
            parts.append(f"campos {f:.2f}")
        tag = self.tag_agreement(e, t)
        if tag is not None:
            s += p["level_weight"] if tag else -2 * p["level_weight"]
            parts.append("marca igual" if tag else "marca diferente")
        comp = self.composition(e, t)
        if comp:
            s += p["known_weight"]
            parts.append(f"composição {comp}")
        parts.append(f"deriva {d:.3f}")
        return s, ", ".join(x for x in parts if x)

    # -- matching ------------------------------------------------------------
    def candidates(self, e: Section) -> list[Section]:
        return [t for t in self.pt if self.scorer.drift(e, t) <= self.p["max_drift"]]

    def run(self) -> list[Pair]:
        """Rounds of acceptance; the margin is measured against every candidate
        of the window, matched or not (a pair is never accepted only because its
        rivals were taken: that is how alphabetical lists go wrong). At the end,
        every pair is scored again with all that was learned and dropped if it
        no longer holds."""
        p = self.p
        free_en = {s.index for s in self.en}
        free_pt = {s.index for s in self.pt}
        window = {e.index: [t.index for t in self.candidates(e)] for e in self.en}
        accepted: list[Pair] = []
        while True:
            scores: dict[tuple[int, int], tuple[float, str]] = {}
            for i in window:
                for j in window[i]:
                    if i in free_en or j in free_pt:
                        scores[(i, j)] = self.score(self.en[i], self.pt[j])
            best_row: dict[int, list[float]] = {}
            best_col: dict[int, list[float]] = {}
            for (i, j), (sc, _) in scores.items():
                best_row.setdefault(i, []).append(sc)
                best_col.setdefault(j, []).append(sc)
            top_row = {i: sorted(v, reverse=True)[:2] for i, v in best_row.items()}
            top_col = {j: sorted(v, reverse=True)[:2] for j, v in best_col.items()}
            chosen = []
            for (i, j), (sc, detail) in scores.items():
                if sc < p["content_min_score"] or i not in free_en or j not in free_pt:
                    continue
                r, c = top_row[i], top_col[j]
                if sc < r[0] or sc < c[0]:
                    continue
                second = max(r[1] if len(r) > 1 else -1e9, c[1] if len(c) > 1 else -1e9)
                if sc - second >= p["content_min_margin"]:
                    chosen.append((i, j, sc, detail))
            # a row/column may tie with itself on two cells: keep one per side
            used_en, used_pt, new = set(), set(), []
            for i, j, sc, detail in sorted(chosen, key=lambda c: -c[2]):
                if i in used_en or j in used_pt:
                    continue
                used_en.add(i)
                used_pt.add(j)
                new.append(Pair(self.en[i], self.pt[j], sc, "content", detail))
            if not new:
                break
            for pair in new:
                accepted.append(pair)
                free_en.discard(pair.en.index)
                free_pt.discard(pair.pt.index)
                self._learn(pair.en, pair.pt)
        self.dropped: list[Pair] = []
        kept = []
        for pair in accepted:
            sc, detail = self.score(pair.en, pair.pt)
            if sc < p["content_min_score"] or self.tag_agreement(pair.en, pair.pt) is False:
                self.dropped.append(Pair(pair.en, pair.pt, sc, "content", detail))
            else:
                kept.append(pair)
        return kept

    def _learn(self, e: Section, t: Section) -> None:
        _, te = split_tag(e.name)
        _, tt = split_tag(t.name)
        if te and tt:
            self.tags.setdefault(normalize(te), Counter())[normalize(tt)] += 1
            self.spelling.setdefault(normalize(te), te)
            self.spelling.setdefault(normalize(tt), tt)
        be, bt = self.base_en[e.index], self.base_pt[t.index]
        if be and bt:
            self.pair_of_en.setdefault(be, bt)
            self.pair_of_pt.setdefault(bt, be)


__all__ = ["ContentMatcher", "split_tag", "fields"]
