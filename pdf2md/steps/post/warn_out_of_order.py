"""warn_out_of_order - changes nothing; reports text the engine put out of
reading order (PDF2MD.md §5.25).

Each Markdown block (paragraph, list item, heading; not tables or images)
is looked up in the pypdf text of its page (±1). If the text right before
its start in the PDF is the end of the Markdown block right before it, the
block is in order. Otherwise:

1. **same block**: the block's own end comes right before its start in the PDF
   (``min_self`` compact characters): the engine swapped pieces of it
   (SWADE PDF 19, "Pequenino": "metro de altura, … Medem cerca de um", text
   around a figure);
2. **other block**: another block, ending an open sentence (no final
   punctuation), ends right before it in the PDF: the sentence goes on
   elsewhere in the Markdown - cut by a box, a table or a figure ("…O fogo
   continua a causar dano no" + table + "começo dos turnos…", SWADE PDF 146).
   A block starting in uppercase only counts when it comes after the other one
   and that one does not end in an all-caps word (credits, titles).

The start of the block and the end of the other one must each appear only
once in the window; otherwise nothing is said. Errs on the side of not warning.
"""

from __future__ import annotations

import re

from ...document import RE_PAGE_MARKER
from ...step import Step, register
from ...text import RE_BOX_MARK, compact

RE_OPEN_END = re.compile(r"[a-zà-úA-ZÀ-Ú0-9,]$")
RE_LOWER_START = re.compile(r"^[a-zà-ú]")


def common_suffix(a: str, b: str) -> int:
    n = 0
    while n < min(len(a), len(b)) and a[-1 - n] == b[-1 - n]:
        n += 1
    return n


def markdown_blocks(text: str, offset: int) -> list[tuple]:
    """[(pdf page, text, compact, is heading or bold label)] of every paragraph
    line, list item and heading."""
    out, page = [], None
    for raw in re.split(r"\n{2,}", text):
        s = raw.strip()
        m = RE_PAGE_MARKER.match(s)
        if m:
            page = int(m.group(1)) + offset
            continue
        if not s or s.startswith(("![", "<!--")):
            continue
        for line in s.split("\n"):
            line = re.sub(r"^>\s*", "", line.strip())     # inside a callout (box)
            if line.startswith("|"):
                continue                     # table rows: pypdf order is unreliable there
            callout = re.match(r"^\[!\w+\][-+]?\s*", line)
            if callout:
                line = line[callout.end():]  # callout header: the box title, if any
            title = bool(callout) or bool(re.match(r"^(?:#+\s|\*\*.*\*\*$)", line))
            t = re.sub(r"^(?:#+|[-*])\s*", "", line)
            t = RE_BOX_MARK.sub("", t).strip()
            c = compact(t)
            if c:
                out.append((page, t, c, title))
    return out


@register
class WarnOutOfOrder(Step):
    name = "warn_out_of_order"
    # runs after move_boxes: a sentence split by a box that the model already
    # rejoined is not reported again (Livro de Regras PDF 9 and 19, Compêndio 21)
    phase = "output"
    view = "text"     # reads a copy: a warning never changes the Markdown
    description = "Só avisa: texto fora da ordem de leitura do PDF."
    params = {
        "snippet": 20,          # compact chars of a block start / end looked up in the PDF
        "max_gap": 3,           # compact chars allowed between the two in the PDF
        "min_self": 12,         # compact chars of the block's own end before its start
        "scan_blocks": 80,      # blocks before/after searched for the other one
        "excerpt_chars": 45,
        "max_review_items": 40,
    }
    requires = {"pdf_page_texts"}
    after = {"join_split_paragraphs", "join_split_list_items", "move_boxes"}

    def run(self, ctx, doc):
        p = self.p
        texts = ctx.data["pdf_page_texts"]
        cache = {}

        def page_text(pg):
            if pg not in cache:
                cache[pg] = compact(texts[pg - 1]) if 1 <= pg <= len(texts) else ""
            return cache[pg]

        blocks = markdown_blocks(doc.text, doc.offset)
        found, seen = [], set()
        for k, (pg, t, c, title) in enumerate(blocks):
            if pg is None or k == 0 or len(c) < 2 * p.snippet or title:
                continue
            window = page_text(pg - 1) + page_text(pg) + page_text(pg + 1)
            head = c[:p.snippet]
            pos = window.find(head)
            if pos < 0 or window.find(head, pos + 1) >= 0:
                continue                         # not found or ambiguous
            upto = window[:pos]
            prev = (blocks[k - 2][2] if k >= 2 else "") + blocks[k - 1][2]
            need = min(len(prev), p.min_self)
            if any(common_suffix(prev, upto[:len(upto) - g]) >= need for g in range(p.max_gap + 1)):
                continue                         # the Markdown predecessor ends there: in order
            n = common_suffix(c, upto)
            if n >= p.min_self and len(c) >= 3 * p.snippet and window.count(c[-n:]) == 1:
                found.append((pg, f"pedaços do mesmo trecho em ordem trocada: '…{t[-p.excerpt_chars:]}' "
                                  f"vem antes de '{t[:p.excerpt_chars]}…' no PDF"))
                continue
            before = upto[-(p.snippet + p.max_gap):]
            for j in range(max(0, k - p.scan_blocks), min(len(blocks), k + p.scan_blocks)):
                if j in (k, k - 1):
                    continue
                x = blocks[j]
                if len(x[2]) < p.snippet or x[3] or not RE_OPEN_END.search(x[1]):
                    continue                     # a title has no final punctuation: not an open sentence
                tail = x[2][-p.snippet:]
                if tail not in before or window.count(tail) != 1:
                    continue
                last_word = x[1].split()[-1]
                if not RE_LOWER_START.match(t) and (j > k or last_word.isupper()):
                    break
                if (x[2][-p.snippet:], head) in seen:
                    break                        # same pair already reported (repeated text)
                seen.add((x[2][-p.snippet:], head))
                where = f"{abs(k - j)} blocos {'antes' if j > k else 'depois'}"
                found.append((pg, f"frase continua em outro lugar ({where}): "
                                  f"'…{x[1][-p.excerpt_chars:]}' ⟂ '{t[:p.excerpt_chars]}…'"))
                break
        rep = ctx.report
        for pg, msg in found[:p.max_review_items]:
            rep.review(f"Pág. PDF {pg}: possível texto fora de ordem: {msg}")
        if len(found) > p.max_review_items:
            rep.review(f"possível texto fora de ordem: mais {len(found) - p.max_review_items} casos "
                       f"não listados (páginas PDF {', '.join(str(f[0]) for f in found[p.max_review_items:][:30])})")
        if found:
            rep.add(f"possível texto fora de ordem: {len(found)} casos em {len({f[0] for f in found})} páginas")
        return doc
