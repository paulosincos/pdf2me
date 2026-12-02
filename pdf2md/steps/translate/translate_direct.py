"""translate_direct - segments made only of glossary terms and numbers."""

from __future__ import annotations

from ...step import Step, register
from ...translate.direct import translate_direct


@register
class TranslateDirect(Step):
    name = "translate_direct"
    phase = "post"
    description = ("Translates without the model the segments made only of glossary terms, numbers and "
                   "dice ('Pace: 6; Parry: 4', headings already in the glossary).")
    params = {"connectors": {"and": "e", "or": "ou"}}   # EN -> PT output words
    requires = frozenset({"segments", "glossary"})

    def run(self, ctx, doc):
        n = 0
        for s in ctx.data["segments"]:
            if not s.protected or s.translation is not None:
                continue
            out = translate_direct(s.protected, s.hits, self.p.connectors)
            if out is not None:
                s.translation, s.status = out, "direct"
                n += 1
        ctx.report.add(f"{n} segments translated without the model (only glossary terms and numbers)")
        return doc
