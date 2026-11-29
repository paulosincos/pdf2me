"""remove_side_tabs - removes the whole line equal to the rotated side tab of
THAT page. A heading stays if a bookmark of that page has the same text
(chapter opening). Port of v2 ``remover_laterais`` (PDF2MD.md §5.17)."""

from __future__ import annotations

import re

from ...document import RE_HEADING
from ...step import Step, register
from ...text import compact


@register
class RemoveSideTabs(Step):
    name = "remove_side_tabs"
    phase = "post"
    view = "pages"
    description = "Remove as abas laterais de capítulo (texto girado) do conteúdo."
    params = {
        # a heading also stays when it ends a heading split in lines whose joined
        # text is in a bookmark of that page: the engine split "Regras dos Campos
        # de Caça" into "REGRAS DOS" + "CAMPOS DE CAÇA", and the second line equals
        # the chapter tab (Compêndio PDF 79). Being merely contained in a bookmark
        # is not enough: "SAVAGE WORLDS" (the tab) is in many SWADE bookmarks
        "keep_bookmark_parts": True,
    }
    requires = {"side_tabs"}
    uses = {"bookmarks"}
    after = {"remove_repeated_lines"}

    def run(self, ctx, doc):
        tabs_by_page = ctx.data["side_tabs"]
        if not tabs_by_page:
            return doc
        bookmarks_of = {}
        for b in ctx.data["bookmarks"] or []:
            bookmarks_of.setdefault(b.pdf_page, []).append(compact(b.title))

        def is_bookmark(pg, key, prev_heading):
            titles = bookmarks_of.get(pg, [])
            if key in titles:
                return True
            return (self.p.keep_bookmark_parts and bool(prev_heading)
                    and any(prev_heading + key in t for t in titles))

        def core_of(line):
            return compact(re.sub(r"^#+\s+|^\*\*(.*)\*\*$", r"\1", line.strip()).strip("* "))

        removed = {}
        for page in doc.pages:
            tabs = tabs_by_page.get(page.pdf_page)
            if not tabs:
                continue
            new = []
            for line in page.lines:
                key = core_of(line)
                prev = next((x for x in reversed(new) if x.strip()), "")
                prev_heading = core_of(prev) if RE_HEADING.match(prev.strip()) else ""
                if key in tabs and not (RE_HEADING.match(line.strip())
                                        and is_bookmark(page.pdf_page, key, prev_heading)):
                    removed[tabs[key]] = removed.get(tabs[key], 0) + 1
                    continue
                new.append(line)
            page.lines[:] = new
        for text, n in sorted(removed.items()):
            ctx.report.review(f"aba lateral (texto girado na borda) removida {n}x: '{text}'")
        return doc
