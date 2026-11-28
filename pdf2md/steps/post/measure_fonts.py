"""measure_fonts - font size of every heading the engine detected.

Provides ``fonts`` (pdf.fonts.FontSizes) with the size ranking already built.
Runs after the removal steps, on the headings that are left.
``threshold``: minimum share of the headings for a font size to get its own
level (old ``--limiar-fonte``; PDF2MD.md §5.3).
"""

from __future__ import annotations

from ...pdf.fonts import FontSizes
from ...step import Step, register


@register
class MeasureFonts(Step):
    name = "measure_fonts"
    phase = "post"
    view = "pages"
    description = "Mede o tamanho de fonte dos títulos para inferir níveis sem marcadores."
    params = {"threshold": 0.035, "group_tolerance": 0.04, "min_headings": 3}
    uses = {"bookmarks"}
    provides = {"fonts"}
    after = {"remove_repeated_lines", "remove_side_tabs"}

    def run(self, ctx, doc):
        fonts = FontSizes(ctx.reader, self.p.group_tolerance, self.p.min_headings)
        fonts.prepare_ranking(doc.pages, self.p.threshold)
        ctx.data["fonts"] = fonts
        bookmarks = ctx.data["bookmarks"]
        if bookmarks:
            ctx.report.add(f"{len(bookmarks)} marcadores lidos do PDF; tamanho de fonte usado "
                           "para os demais títulos.")
        else:
            ctx.report.add("Sem marcadores no PDF: níveis de título inferidos pelo tamanho da fonte "
                           f"({len(fonts.level_by_rank)} tamanhos de título detectados).")
        return doc
