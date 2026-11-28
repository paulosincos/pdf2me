"""fix_heading_levels - the level of every heading (PDF2MD.md §5.1-5.3).

For each heading line, in this order:

1. matches an unused bookmark of the same page (±1) -> bookmark level;
2. repeats a used bookmark of an earlier page near the top -> continuation
   header, removed;
3. "CAPÍTULO" and/or a lone number right before it at the top of the page ->
   chapter opening ``#`` (Tormenta 20: "1" + "Construção de personagem");
4. label ("Habilidades Especiais:") -> bold; fake heading (table header,
   price, stats) -> plain text;
5. font size -> level (never at or above the level of the last bookmark
   heading);
6. otherwise: ``#`` stays; deeper headings get "last level + 1" for review.

Port of v2 ``corrigir_titulos``.
"""

from __future__ import annotations

import re

from ...document import RE_HEADING
from ...headings import is_fake_heading, is_label
from ...step import Step, register
from ...text import normalize, similar

RE_CHAPTER_WORD = r"(?i)(cap[ií]tulo|chapter)\s*\d{0,2}|\d{1,2}"


@register
class FixHeadingLevels(Step):
    name = "fix_heading_levels"
    phase = "post"
    view = "pages"
    description = "Ajusta o nível dos títulos (marcadores, fonte, abertura de capítulo) e desfaz falsos títulos."
    params = {"continuation_max_line": 6}   # continuation header only in the first lines of a page
    requires = {"fonts"}
    uses = {"bookmarks"}

    def run(self, ctx, doc):
        bookmarks = ctx.data["bookmarks"] or []
        fonts = ctx.data["fonts"]
        rep = ctx.report
        by_page = {}
        for b in bookmarks:
            by_page.setdefault(b.pdf_page, []).append(b)

        def near(pdf_page):
            return [b for p in (pdf_page - 1, pdf_page, pdf_page + 1) for b in by_page.get(p, [])]

        # 1st pass: calibrate font size -> level with the headings found in the bookmarks
        if bookmarks:
            for page in doc.pages:
                if page.pdf_page is None:
                    continue
                cand = near(page.pdf_page)
                for line in page.lines:
                    m = RE_HEADING.match(line)
                    if m:
                        target = next((b for b in cand if similar(m.group(2), b.title)), None)
                        if target:
                            fonts.vote(fonts.size(page.pdf_page, m.group(2)), target.level)

        last_level = 1
        last_bookmark_level = 0
        for page in doc.pages:
            pg = page.pdf_page
            if pg is None:
                continue
            lines = page.lines
            cand = near(pg)
            for i, line in enumerate(lines):
                m = RE_HEADING.match(line)
                if not m:
                    continue
                text = m.group(2).strip()
                target = next((b for b in cand if not b.used and similar(text, b.title)), None)
                if target:
                    target.used = True
                    last_level = last_bookmark_level = target.level
                    new = "#" * target.level + " " + text
                    if new != line:
                        rep.add(f"Pág. PDF {pg}: nível ajustado  '{line}' -> '{new}'")
                    lines[i] = new
                    continue
                # heading repeated on a following page (continuation header)
                repeated = next((b for b in cand
                                 if b.used and normalize(text) == normalize(b.title)
                                 and b.pdf_page < pg), None)
                if repeated and i < self.p.continuation_max_line:
                    rep.add(f"Pág. PDF {pg}: título de continuação removido  '{line}'")
                    lines[i] = ""
                    continue
                # chapter opening without bookmark
                before = [(k, l.strip()) for k, l in enumerate(lines[:i]) if l.strip()]
                top = all(re.fullmatch(r"(?i)(cap[ií]tulo|chapter)?\s*\d{0,2}|!\[.*|<!--.*", t)
                          for _, t in before)
                if before and top and any(re.fullmatch(RE_CHAPTER_WORD, t) for _, t in before[-3:]):
                    for k, t in before[-3:]:
                        if re.fullmatch(RE_CHAPTER_WORD, t):
                            lines[k] = ""
                    last_level = 1
                    new = "# " + text
                    rep.review(f"Pág. PDF {pg}: abertura de capítulo  '{line}' -> '{new}'")
                    lines[i] = new
                    continue
                if is_label(text):
                    lines[i] = f"**{text}**"
                    rep.add(f"Pág. PDF {pg}: rótulo em negrito  '{line}'")
                elif is_fake_heading(text):
                    lines[i] = text
                    rep.add(f"Pág. PDF {pg}: falso título (tabela/preço/perfil) virou texto  '{line}'")
                elif (font_level := fonts.level(fonts.size(pg, text))) is not None:
                    # a heading outside the bookmarks cannot take a level the bookmarks
                    # cover: it goes below the last bookmark heading
                    if last_bookmark_level and font_level <= last_bookmark_level:
                        font_level = min(6, last_bookmark_level + 1)
                    last_level = font_level
                    new = "#" * font_level + " " + text
                    if new != line:
                        rep.add(f"Pág. PDF {pg}: nível pelo tamanho da fonte  '{line}' -> '{new}'")
                    lines[i] = new
                elif len(m.group(1)) == 1:
                    last_level = 1   # "#" without bookmark (Créditos, Índice...) stays
                else:
                    level = min(6, last_level + 1)
                    new = "#" * level + " " + text
                    if new != line:
                        rep.review(f"Pág. PDF {pg}: título sem marcador, nível relativo  '{line}' -> '{new}'")
                    lines[i] = new
        return doc
