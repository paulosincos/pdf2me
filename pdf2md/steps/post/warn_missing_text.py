"""warn_missing_text - changes nothing; reports PDF text that is not in the
Markdown (PDF2MD.md §5.24).

The engine sometimes loses text: lines near a figure, outside its box
(Numenera PDF 29), pieces of a paragraph split into one-line items. For each
page, the pypdf text lines are compared with the compact Markdown of the pages
around it (``page_window``: tables that cross pages are exported on the first
one). A line is covered by the longest runs of its words found in the
Markdown; a found run shorter than ``min_match`` compact characters does not
count (short words are found anywhere). Missing words in a row, across lines,
form a stretch. Inside a stretch, characters that belong to a piece of
``min_match``+ compact characters found in the Markdown are discounted (words
glued by the PDF); stretches with ``min_missing_chars`` or more left are
reported as ``[REVISAR] texto do PDF ausente do Markdown``.

Never reported: lines with a watermark or running header
(``detect_repeated_lines``: the watermark has personal data), side tabs, and
lines that repeat on ``repeat_pages`` pages of the range. Text drawn twice
(outline + fill, Tormenta 20: "Construção de Construção de") is read once.

Errs on the side of not warning. Measured in §5.24.
"""

from __future__ import annotations

from collections import Counter

from ...document import split_pages
from ...step import Step, register
from ...text import compact


def undouble(words: list[str]) -> list[str]:
    """'Construção de Construção de' -> 'Construção de' (same text drawn twice)."""
    n = len(words)
    if n >= 2 and n % 2 == 0 and words[:n // 2] == words[n // 2:]:
        return words[:n // 2]
    if n == 1 and len(words[0]) >= 8 and len(words[0]) % 2 == 0 \
            and words[0][:len(words[0]) // 2] == words[0][len(words[0]) // 2:]:
        return [words[0][:len(words[0]) // 2]]        # "personagempersonagem"
    return words


def missing_words(words: list[str], near: str, min_match: int) -> list[bool]:
    """For each word: is it outside every run of words found in ``near``?"""
    n = len(words)
    out = [True] * n
    i = 0
    while i < n:
        j_found = None
        for j in range(n, i, -1):
            c = compact(" ".join(words[i:j]))
            if not c:                       # punctuation only: never missing
                j_found = j
                break
            if (len(c) >= min_match or (i == 0 and j == n)) and c in near:
                j_found = j
                break
        if j_found is None:
            i += 1
            continue
        for k in range(i, j_found):
            out[k] = False
        i = j_found
    return out


def uncovered_chars(c: str, near: str, min_match: int) -> int:
    """Characters of compact ``c`` outside every piece of ``min_match``+ chars found
    in ``near``. Catches words glued by the PDF ("OFICIAIS NÃO-COMISSIONADOSOFICIAIS":
    a title drawn twice) that the word runs cannot split."""
    i, miss = 0, 0
    while i < len(c):
        k = i + min_match
        if k > len(c) or c[i:k] not in near:
            miss += 1
            i += 1
            continue
        while k < len(c) and c[i:k + 1] in near:
            k += 1
        i = k
    return miss


def missing_stretches(lines: list[list[str]], near: str, min_match: int) -> list[list[str]]:
    """Missing words in a row (across lines), as lists of words."""
    stretches, cur = [], []
    for words in lines:
        for word, miss in zip(words, missing_words(words, near, min_match)):
            if miss and compact(word):
                cur.append(word)
            elif not miss and compact(word):
                if cur:
                    stretches.append(cur)
                cur = []
    if cur:
        stretches.append(cur)
    return stretches


@register
class WarnMissingText(Step):
    name = "warn_missing_text"
    phase = "post"
    view = "text"     # reads a copy of the pages: a warning never re-joins (changes) the Markdown
    description = "Só avisa: texto do PDF que não aparece no Markdown."
    params = {
        "page_window": 3,          # Markdown pages around the PDF page searched (±)
        "min_match": 12,           # compact chars for a found run of words to count
        "min_missing_chars": 30,   # compact chars of a missing stretch to report (§5.24)
        "repeat_pages": 3,         # line on this many pages of the range = repeated, ignored
        "excerpt_chars": 100,
        "max_review_items": 40,
    }
    requires = {"pdf_page_texts"}
    uses = {"repeated_lines", "side_tabs"}
    after = {"join_split_paragraphs", "join_split_list_items", "remove_repeated_lines",
             "remove_side_tabs"}

    def run(self, ctx, doc):
        p = self.p
        texts = ctx.data["pdf_page_texts"]
        pages = doc.pages if doc.view == "pages" else split_pages(doc.text, doc.offset)
        md = {pg.pdf_page: compact("\n".join(pg.lines)) for pg in pages
              if pg.pdf_page is not None and 1 <= pg.pdf_page <= len(texts)}
        if not md:
            return doc
        blocked = [compact(entry[0]) for entry in (ctx.data["repeated_lines"] or [])]
        blocked = [b for b in blocked if len(b) >= 4]
        tabs = ctx.data["side_tabs"] or {}
        pdf_lines = {pg: [ln for ln in (l.split() for l in texts[pg - 1].split("\n")) if ln]
                     for pg in md}
        on_pages = Counter(c for lines in pdf_lines.values()
                           for c in {compact(" ".join(w)) for w in lines})
        found = []
        for pg in sorted(md):
            near = "".join(md.get(q, "") for q in range(pg - p.page_window, pg + p.page_window + 1))
            page_tabs = [t for t in (tabs.get(pg) or {}) if len(t) >= 4]
            lines = []
            for words in pdf_lines[pg]:
                c = compact(" ".join(words))
                if on_pages[c] >= p.repeat_pages and len(md) >= p.repeat_pages:
                    continue
                if any(b in c for b in blocked) or any(t in c for t in page_tabs):
                    continue            # watermark / header / side tab: never in the report
                half = len(c) // 2
                if len(c) >= 8 and len(c) % 2 == 0 and c[:half] == c[half:] and c[:half] in near:
                    continue            # drawn twice, glued: "RETROPUNK PUBLICAÇÕESRETROPUNK PUBLICAÇÕES"
                lines.append(undouble(words))
            for stretch in missing_stretches(lines, near, p.min_match):
                size = uncovered_chars(compact(" ".join(stretch)), near, p.min_match)
                if size >= p.min_missing_chars:
                    found.append((pg, size, " ".join(stretch)))
        rep = ctx.report
        for pg, size, text in found[:p.max_review_items]:
            excerpt = text if len(text) <= p.excerpt_chars else text[:p.excerpt_chars] + "…"
            rep.review(f"Pág. PDF {pg}: texto do PDF ausente do Markdown ({size} caract.): '{excerpt}'")
        if len(found) > p.max_review_items:
            rep.review(f"texto do PDF ausente do Markdown: mais {len(found) - p.max_review_items} "
                       f"trechos não listados (páginas PDF {', '.join(str(f[0]) for f in found[p.max_review_items:][:30])})")
        if found:
            rep.add(f"texto do PDF ausente do Markdown: {len(found)} trechos em "
                    f"{len({f[0] for f in found})} páginas")
        return doc
