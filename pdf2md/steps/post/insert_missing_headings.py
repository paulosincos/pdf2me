"""insert_missing_headings - bookmark titles the engine lost (decorative
titles). For each unused bookmark of a converted page:

(a) the title is there as a plain line -> promoted to heading;
(b) else, find the title in the PDF text (1 to 3 lines) and the start of the
    next paragraph; insert the heading before that paragraph.

Never inside a floating box. Index/navigation entries ("1", "A") are skipped.
Port of v2 ``inserir_titulos_ausentes`` (PDF2MD.md §5.1).
"""

from __future__ import annotations

import re

from ...step import Step, register
from ...text import compact


@register
class InsertMissingHeadings(Step):
    name = "insert_missing_headings"
    phase = "post"
    view = "pages"
    description = "Insere títulos dos marcadores do PDF que o motor perdeu."
    params = {"min_title_length": 3, "min_following_length": 12, "following_prefix": 25}
    uses = {"bookmarks"}
    after = {"fix_heading_levels"}

    def run(self, ctx, doc):
        bookmarks = ctx.data["bookmarks"]
        if not bookmarks:
            return doc
        rep = ctx.report
        index = {p.pdf_page: p.lines for p in doc.pages if p.pdf_page is not None}
        text_cache = {}

        def pdf_lines(pg):
            if pg not in text_cache:
                try:
                    text_cache[pg] = (ctx.reader.pages[pg - 1].extract_text() or "").split("\n")
                except Exception:
                    text_cache[pg] = []
            return text_cache[pg]

        for b in bookmarks:
            if b.used or len(compact(b.title)) < self.p.min_title_length:
                continue
            pg = b.pdf_page
            lines = index.get(pg)
            if lines is None and (not index or pg < min(index) or pg > max(index)):
                continue   # outside the converted pages (--pages), or Markdown without page markers
            if lines is None:
                rep.review(f"Título ausente sem página no Markdown: '{b.title}' (PDF {pg})")
                continue
            target = compact(b.title)
            heading = "#" * b.level + " " + b.title

            # already the title of a floating box callout
            if any(l.startswith("> [!") and compact(l.split("]", 1)[-1]) == target for l in lines):
                b.used = True
                continue

            # (a) title present as a plain line
            pos = next((i for i, l in enumerate(lines)
                        if l.strip() and compact(l.strip().strip("*")) == target), None)
            if pos is not None:
                lines[pos] = heading
                b.used = True
                rep.add(f"Pág. PDF {pg}: linha comum promovida a título  '{heading}'")
                continue

            # (b) find it through the PDF text: title + start of the next paragraph
            pdf = pdf_lines(pg)
            for k in range(len(pdf)):
                for n in (1, 2, 3):
                    if compact(" ".join(pdf[k:k + n])) == target:
                        following = compact(" ".join(pdf[k + n:k + n + 3]))[:self.p.following_prefix]
                        if len(following) >= self.p.min_following_length:
                            pos = next((i for i, l in enumerate(lines)
                                        if compact(l).startswith(following)
                                        or compact(re.sub(r"^[-*]\s+", "", l)).startswith(following)),
                                       None)
                        break
                if pos is not None:
                    break
            if pos is not None and lines[pos].startswith(">"):
                rep.review(f"Título '{b.title}' (PDF {pg}) fica dentro de um quadro; não inserido")
                b.used = True
                continue
            if pos is not None:
                lines.insert(pos, "")
                lines.insert(pos, heading)
                b.used = True
                rep.add(f"Pág. PDF {pg}: título inserido  '{heading}'")
                continue
            rep.review(f"Título dos marcadores não localizado: '{b.title}' (PDF {pg}, nível {b.level})")
        return doc
