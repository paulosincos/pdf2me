"""collapse_blank_lines - at most one blank line between blocks."""

from __future__ import annotations

import re

from ...step import Step, register


@register
class CollapseBlankLines(Step):
    name = "collapse_blank_lines"
    phase = "post"
    view = "text"
    description = "Deixa no máximo uma linha em branco entre blocos."

    def run(self, ctx, doc):
        doc.text = re.sub(r"\n{3,}", "\n\n", doc.text)
        return doc
