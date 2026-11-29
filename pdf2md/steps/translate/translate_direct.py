"""translate_direct - segments made only of glossary terms and numbers."""

from __future__ import annotations

from ...step import Step, register
from ...translate.direct import translate_direct


@register
class TranslateDirect(Step):
    name = "translate_direct"
    phase = "post"
    description = ("Traduz sem o modelo os segmentos feitos só de termos do glossário, números e "
                   "dados ('Pace: 6; Parry: 4', títulos já no glossário).")
    params = {"connectors": {"and": "e", "or": "ou"}}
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
        ctx.report.add(f"{n} segmentos traduzidos sem o modelo (só termos do glossário e números)")
        return doc
