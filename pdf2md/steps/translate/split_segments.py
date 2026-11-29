"""split_segments - the Markdown as segments, inline markup protected."""

from __future__ import annotations

from ...step import Step, register
from ...translate.blocks import split
from ...translate.protect import protect


@register
class SplitSegments(Step):
    name = "split_segments"
    phase = "post"
    description = ("Divide o Markdown em segmentos traduzíveis (títulos, parágrafos, itens, células, "
                   "quadros) e protege a marcação em linha.")
    params = {"pages": ""}    # "A-B": only the printed pages A to B (the rest is left out)
    provides = frozenset({"segments"})

    def run(self, ctx, doc):
        segments = split(doc.text)
        first, last = _range(self.p.pages)
        if first is not None:
            inside = [s for s in segments if s.page is not None and first <= s.page <= last]
            if not inside:
                raise ValueError(f"split_segments: nenhuma página entre {first} e {last}")
            k0 = segments.index(inside[0])
            k1 = segments.index(inside[-1])
            # from the marker of the first page to the end of the last one
            while k0 > 0 and segments[k0 - 1].page == first:
                k0 -= 1
            segments = segments[k0:k1 + 1]
        for s in segments:
            if s.translatable:
                s.protected, s.table = protect(s.text)
        ctx.data["segments"] = segments
        n = sum(1 for s in segments if s.translatable)
        ctx.report.add(f"{n} segmentos traduzíveis, {sum(len(s.text.split()) for s in segments if s.translatable)} palavras")
        return doc


def _range(value: str):
    if not value:
        return None, None
    a, _, b = str(value).partition("-")
    return int(a), int(b or a)
