"""join_hyphenation - words hyphenated at a line, paragraph or column break.
Not reported (too many). (README.md, "Step rules")"""

from __future__ import annotations

import re

from ...step import Step, register

LOWER = "a-záéíóúâêôãõç"   # lowercase letters of the books (PT)


@register
class JoinHyphenation(Step):
    name = "join_hyphenation"
    phase = "post"
    view = "text"
    description = "Joins words hyphenated at a line or paragraph break."

    def run(self, ctx, doc):
        md = doc.text
        # "palavra-\n\ncontinuação" or "palavra-\n- continuação" (paragraph/column break)
        md = re.sub(rf"([{LOWER}])-\n+(?:-\s+(?:\d+(?:-\d+)?\s+)?)?([{LOWER}])", r"\1\2", md)
        # "bra- vamente" inside a line
        md = re.sub(rf"([{LOWER}]{{2}})- ([{LOWER}]{{2,}})", r"\1\2", md)
        doc.text = md
        return doc
