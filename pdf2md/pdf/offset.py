"""Offset = PDF page - printed page number. Port of v2 ``estimar_offset`` (PDF2MD.md §5.9).

On each sampled page, lines that are only a 1-3 digit number vote for
(page - number); the most voted offset wins. Pages with a number that does
not fit the winner are reported as divergent (inserts, maps without number).
"""

from __future__ import annotations

import re
from collections import Counter

from .text import sample_pages


def estimate_offset(reader, pages=None, max_offset: int = 60):
    """{offset, votes, samples, divergent: [(page, [offsets])]} or None."""
    n = len(reader.pages)
    pages = pages or sample_pages(n)
    votes, per_page = Counter(), []
    for pg in pages:
        try:
            text = reader.pages[pg - 1].extract_text() or ""
        except Exception:
            continue
        numbers = {int(l) for l in (x.strip() for x in text.splitlines()) if re.fullmatch(r"\d{1,3}", l)}
        cand = {pg - x for x in numbers if 0 <= pg - x < max_offset}
        votes.update(cand)
        per_page.append((pg, cand))
    if not votes:
        return None
    offset, n_votes = votes.most_common(1)[0]
    with_number = [(pg, c) for pg, c in per_page if c]
    divergent = [(pg, sorted(c)) for pg, c in with_number if offset not in c]
    return {"offset": offset, "votes": n_votes, "samples": len(with_number), "divergent": divergent}
