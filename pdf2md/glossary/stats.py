"""Terms of the stat blocks and requirement lines of aligned sections.

The core vocabulary (attributes, skills, Pace/Parry/Toughness, ranks) is not in
headings: it is in the stat blocks of hundreds of creatures and in the
requirements of the Edges, which the two editions print with the same values:

    Attributes: Agility d8, Smarts d4, Spirit d4, Strength d8, Vigor d10
    Atributos: Agilidade d8, Astúcia d4, Espírito d4, Força d8, Vigor d10

In each pair of aligned sections, every EN item "Name value" votes for the PT
items with the same value (dice, "Name: number"); a value shared by several
items splits the vote. Over many sections the true pair gathers the votes and
the chance ones scatter. The first item of a requirement line ("Novice" x
"Novato") votes by position. The converter may glue the stat block to the
paragraph before it, so items are found anywhere in the body, not by line.
"""

from __future__ import annotations

import difflib
import re
from collections import Counter, defaultdict

from ..text import normalize
from . import table

NAME = r"[A-ZÀ-Ý][\w'’\-]*(?:\s+(?:(?:de|da|do|das|dos|of|the|e|and)\s+)?[A-ZÀ-Ý][\w'’\-]*){0,3}"
RE_DICE_ITEM = re.compile(rf"(?<![\w'’])({NAME})\s+(\d*d\d+(?:\s*[+\-−–]\s*\d+)?)\+?(?![\w])")
RE_LABEL = re.compile(rf"(?<![\w'’])({NAME}):")
RE_NUMBER_ITEM = re.compile(rf"(?<![\w'’])({NAME}):\s*(\d+)(?:\s*\(\d+\))?(?=\s*[;,.\n]|\s*$|\s+[A-ZÀ-Ý])")


def items(text: str, labels_to_skip: set[str]) -> list[tuple[str, str]]:
    """(name, value) of a text, in order. A label glued before the first item
    ("Atributos: Agilidade d8") is not part of the name (the name never has a
    colon); ``labels_to_skip`` drops names that are only labels."""
    found = []
    for m in RE_DICE_ITEM.finditer(text):
        value = re.sub(r"\s+", "", m.group(2)).replace("−", "-").replace("–", "-")
        found.append((m.start(), m.group(1).strip(), "dado " + value.lower()))
    for m in RE_NUMBER_ITEM.finditer(text):
        found.append((m.start(), m.group(1).strip(), "número " + m.group(2)))
    return [(n, v) for _, n, v in sorted(found) if normalize(n) not in labels_to_skip]


def first_requirement(body: str, prefixes: list[str]) -> str | None:
    """The first item of the requirement line ("Novice" of "Requirements:
    Novice, Agility d8+")."""
    for line in body.split("\n")[:4]:
        for prefix in prefixes:
            m = re.match(rf"\s*{re.escape(prefix)}\s*:\s*([^,;\n]+)", line, re.IGNORECASE)
            if m:
                value = m.group(1).strip()
                if not re.search(r"\d", value) and len(value.split()) <= 3:
                    return value
    return None


def _decide(counts: Counter, p: dict) -> tuple[str, float, float, bool] | None:
    """(PT name, votes, share, official?) or None (too few votes)."""
    ranked = counts.most_common(2)
    best, n = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0.0
    total = sum(counts.values())
    share = n / total if total else 0.0
    if n < p["stat_min_votes_proposed"] or share < p["stat_min_share_proposed"]:
        return None
    official = n >= p["stat_min_votes"] and share >= p["stat_min_share"] and n >= 2 * second
    return best, n, share, official


def vote(pairs, p: dict) -> tuple[dict[str, Counter], dict[str, str], dict[str, str], set[str]]:
    """Votes over the pairs matched by content, in rounds: after each round the
    pairs already decided as official are removed from every section
    ("explained"), so the items that shared their values get clearer votes.

    Returns (EN name -> Counter(PT name) of the last round, normalized name ->
    spelling, EN -> PT decided in earlier rounds, EN labels seen as "Label:")."""
    spelling: dict[str, str] = {}
    skip = {normalize(x) for x in p["stat_labels"]}
    sections = []
    for pair in pairs:
        if not pair.matched or pair.how != "content":
            continue
        ie = [(normalize(n), v) for n, v in items(pair.en.body, skip)]
        it = [(normalize(n), v) for n, v in items(pair.pt.body, skip)]
        for (n, _), raw in zip(ie, items(pair.en.body, skip)):
            spelling.setdefault(n, raw[0])
        for (n, _), raw in zip(it, items(pair.pt.body, skip)):
            spelling.setdefault(n, raw[0])
        ra = first_requirement(pair.en.body, p["body_heading_prefixes"])
        rb = first_requirement(pair.pt.body, p["body_heading_prefixes"])
        req = None
        if ra and rb:
            req = (normalize(ra), normalize(rb))
            spelling.setdefault(req[0], ra)
            spelling.setdefault(req[1], rb)
        sections.append((ie, it, req))
    labels = set()
    for pair in pairs:
        if pair.matched and pair.how == "content":
            labels.update(normalize(m.group(1)) for m in RE_LABEL.finditer(pair.en.body))
    decided: dict[str, str] = {}
    for _ in range(p["stat_rounds"]):
        votes: dict[str, Counter] = defaultdict(Counter)
        taken_pt = set(decided.values())
        for ie, it, req in sections:
            ie = [x for x in ie if x[0] not in decided]
            it = [x for x in it if x[0] not in taken_pt]
            # same values in the same order (attributes: always in the same order in
            # both languages): one full vote per position
            matcher = difflib.SequenceMatcher(None, [v for _, v in ie], [v for _, v in it],
                                              autojunk=False)
            in_run_en, in_run_pt = set(), set()
            for block in matcher.get_matching_blocks():
                if block.size < p["stat_min_run"]:
                    continue
                for k in range(block.size):
                    a, b = ie[block.a + k][0], it[block.b + k][0]
                    votes[a][b] += 1.0
                    in_run_en.add(block.a + k)
                    in_run_pt.add(block.b + k)
            # the rest: votes split among the items with the same value
            by_value_pt: dict[str, list[str]] = defaultdict(list)
            for k, (name, value) in enumerate(it):
                if k not in in_run_pt:
                    by_value_pt[value].append(name)
            by_value_en: dict[str, list[str]] = defaultdict(list)
            for k, (name, value) in enumerate(ie):
                if k not in in_run_en:
                    by_value_en[value].append(name)
            for value, names_en in by_value_en.items():
                names_pt = by_value_pt.get(value)
                if not names_pt:
                    continue
                weight = 1.0 / (len(names_en) * len(names_pt))
                for a in names_en:
                    for b in names_pt:
                        votes[a][b] += weight
            if req and req[0] not in decided:
                votes[req[0]][req[1]] += 1.0
        new = {}
        for en, counts in votes.items():
            d = _decide(counts, p)
            if d and d[3] and d[0] not in taken_pt:
                new[en] = d[0]
        if not new:
            break
        decided.update(new)
    return votes, spelling, decided, labels


def terms_from_votes(votes: dict[str, Counter], spelling: dict[str, str], decided: dict[str, str],
                     labels: set[str], label: str, p: dict) -> list[table.Term]:
    """Terms: the pairs decided in the rounds (official) and the rest of the
    last round (proposed when the votes allow). A name that is two other
    names glued ("Novice Power Points" = "Novice" + "Power Points": a stat
    line printed without separators) is left out."""
    names = set(decided) | set(votes) | labels
    out = []

    def glued(en: str) -> bool:
        w = en.split()
        return any(" ".join(w[:k]) in names and " ".join(w[k:]) in names for k in range(1, len(w)))

    for en, pt in decided.items():
        if glued(en):
            continue
        out.append(table.Term(en=spelling.get(en, en), pt=spelling.get(pt, pt), cls="stat",
                              status="official", source=f"{label}: blocos de estatística",
                              confidence=1.0))
    for en, counts in votes.items():
        if en in decided or glued(en):
            continue
        d = _decide(counts, p)
        if d is None:
            continue
        best, n, share, _ = d
        out.append(table.Term(en=spelling.get(en, en), pt=spelling.get(best, best), cls="stat",
                              status="proposed", confidence=round(share, 2),
                              source=f"{label}: {n:.1f} votos de {sum(counts.values()):.1f} em "
                                     "blocos de estatística", note="poucos votos ou empate"))
    return out


__all__ = ["items", "first_requirement", "vote", "terms_from_votes"]
