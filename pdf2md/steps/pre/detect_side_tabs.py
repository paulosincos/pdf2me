"""detect_side_tabs - chapter tabs printed as rotated text on the page edge.

Provides ``side_tabs``: {pdf page: {compact key: text}} of rotated (90°) text
repeated on several pages. Port of v2 ``detectar_laterais`` (PDF2MD.md §5.17).

Measured: SWADE "CAPÍTULO 1" (32 pages), Livro de Regras "TERRA DE NINGUÉM"
(14), Compêndio "RELÍQUIAS" (9); rotated credits appear on 1-2 pages only.
"""

from __future__ import annotations

import re
from collections import defaultdict

from ...step import Step, register
from ...text import compact


@register
class DetectSideTabs(Step):
    name = "detect_side_tabs"
    phase = "pre"
    description = "Acha abas laterais (texto girado na borda) repetidas em várias páginas."
    params = {"min_pages": 3, "min_length": 3, "max_length": 60}
    provides = {"side_tabs"}

    def run(self, ctx, doc):
        ctx.data["side_tabs"] = self.detect(ctx.reader)

    def detect(self, reader):
        by_page = defaultdict(dict)
        pages_of = defaultdict(set)
        for i, page in enumerate(reader.pages):
            pieces = []

            def visitor(text, cm, tm, font_dict, font_size):
                t = (text or "").strip()
                if not t:
                    return
                a = tm[0] * cm[0] + tm[1] * cm[2]
                b = tm[0] * cm[1] + tm[1] * cm[3]
                if abs(a) < 1e-3 and abs(b) > 1e-3:      # baseline is vertical
                    pieces.append(t)

            try:
                page.extract_text(visitor_text=visitor)
            except Exception:
                continue
            for t in pieces + ([" ".join(pieces)] if len(pieces) > 1 else []):
                t = re.sub(r"\s+", " ", t).strip()
                if self.p.min_length <= len(t) <= self.p.max_length:
                    key = compact(t)
                    by_page[i + 1][key] = t
                    pages_of[key].add(i + 1)
        return {pg: {k: t for k, t in d.items() if len(pages_of[k]) >= self.p.min_pages}
                for pg, d in by_page.items()}
