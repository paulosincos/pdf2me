"""read_pdf_text - whole PDF text (compact), used to confirm that two pieces of
the Markdown really follow each other in the book before joining them.

Provides ``pdf_text``. Disabling it makes the join steps join without that
check (not recommended: PDF2MD.md §5.18).
"""

from __future__ import annotations

from ...pdf.text import compact_pdf_text
from ...step import Step, register


@register
class ReadPdfText(Step):
    name = "read_pdf_text"
    phase = "pre"
    description = "Lê o texto corrido do PDF (para conferir uniões de parágrafo)."
    provides = {"pdf_text"}

    def run(self, ctx, doc):
        ctx.data["pdf_text"] = compact_pdf_text(ctx.reader)
