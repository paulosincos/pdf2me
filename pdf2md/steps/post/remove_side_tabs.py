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
    requires = {"side_tabs"}
    uses = {"bookmarks"}
    after = {"remove_repeated_lines"}

    def run(self, ctx, doc):
        tabs_by_page = ctx.data["side_tabs"]
        if not tabs_by_page:
            return doc
        bookmark_titles = {(b.pdf_page, compact(b.title)) for b in ctx.data["bookmarks"] or []}
        removed = {}
        for page in doc.pages:
            tabs = tabs_by_page.get(page.pdf_page)
            if not tabs:
                continue
            new = []
            for line in page.lines:
                core = re.sub(r"^#+\s+|^\*\*(.*)\*\*$", r"\1", line.strip()).strip("* ")
                key = compact(core)
                if key in tabs and not (RE_HEADING.match(line.strip())
                                        and (page.pdf_page, key) in bookmark_titles):
                    removed[tabs[key]] = removed.get(tabs[key], 0) + 1
                    continue
                new.append(line)
            page.lines[:] = new
        for text, n in sorted(removed.items()):
            ctx.report.review(f"aba lateral (texto girado na borda) removida {n}x: '{text}'")
        return doc
