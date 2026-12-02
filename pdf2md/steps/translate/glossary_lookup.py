"""glossary_lookup - loads the glossary and finds its terms in each segment."""

from __future__ import annotations

from pathlib import Path

from ...glossary import table
from ...step import Step, register
from ...translate.lookup import Glossary


@register
class GlossaryLookup(Step):
    name = "glossary_lookup"
    phase = "post"
    description = ("Loads the glossary (TSV) and finds its terms in each segment; 'divergent' "
                   "terms go to the report, not to the model.")
    params = {"path": "glossary/glossary.tsv", "include_proposed": False}
    requires = frozenset({"segments"})
    provides = frozenset({"glossary"})

    def run(self, ctx, doc):
        path = Path(self.p.path)
        if not path.is_file():
            raise FileNotFoundError(f"glossary not found: {path} (use --glossary)")
        terms = table.load(path)
        g = Glossary(terms, self.p.include_proposed)
        ctx.data["glossary"] = g
        found = 0
        divergent = {t.key: t for t in terms if t.status == "divergent"}
        seen_divergent = set()
        for s in ctx.data["segments"]:
            if not s.protected:
                continue
            s.hits = g.find(s.protected)
            found += len(s.hits)
            for key, t in divergent.items():
                if key not in seen_divergent and t.en in s.text:
                    seen_divergent.add(key)
                    ctx.report.review(f"term with different translations in the glossary, not used: "
                                      f"'{t.en}' = {t.pt}", page=s.page)
        ctx.report.add(f"glossary {path.name}: {len(g.terms)} usable terms; {found} occurrences")
        return doc
