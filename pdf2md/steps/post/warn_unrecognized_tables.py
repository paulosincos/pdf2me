"""warn_unrecognized_tables - changes nothing; reports pages with signs of a
table the engine read as loose text: a column header line outside any table,
or several loose values on lines of their own. Port of v2
``avisar_tabelas_nao_reconhecidas`` (PDF2MD.md §5.19).

Measured: Favores (Livro de Regras p. 62) has "2", "3", "4" loose between
paragraphs; known false positive: the Compêndio index.
"""

from __future__ import annotations

import re

from ...step import Step, register
from ...text import normalize

COLUMN_WORDS = {"custo", "peso", "tamanho", "manob", "vel", "resistencia", "trip", "dano",
                "alcance", "pa", "cdt", "tiros", "for", "min", "classe", "pgto", "item",
                "aparar", "armadura", "rolagem", "efeito", "valor"}
RE_LOOSE_VALUE = re.compile(r"^(?:-\s+)?(?:[-+]?\$?\d[\d.,]*\s*(?:km/h|kg|K|\(\d+\)|\([A-Za-zÀ-ú]+\))?"
                            r"|\d+\+\d+|-)$")


@register
class WarnUnrecognizedTables(Step):
    name = "warn_unrecognized_tables"
    phase = "post"
    view = "pages"
    description = "Só avisa: páginas com sinais de tabela lida como texto solto."
    params = {"min_loose_values": 3, "min_header_words": 2, "max_header_words": 10,
              "column_word_share": 0.4}
    after = {"rebuild_roll_tables"}

    def run(self, ctx, doc):
        p = self.p
        for page in doc.pages:
            reasons = []
            loose = 0
            for line in page.lines:
                t = line.strip()
                if not t or t.startswith("|"):
                    continue
                if RE_LOOSE_VALUE.match(t):
                    loose += 1
                    continue
                words = [normalize(w).strip(".:") for w in re.sub(r"^#+\s*", "", t).split()]
                if re.match(r"(#|-\s|\*)", t) or ":" in t:
                    continue    # headings, lists and labels ("Armadura +5: …") are not column headers
                hits = sum(w in COLUMN_WORDS for w in words)
                if p.min_header_words <= len(words) <= p.max_header_words and hits >= 2 \
                        and hits >= p.column_word_share * len(words):
                    reasons.append(f"cabeçalho de colunas fora de tabela: '{t[:50]}'")
            if loose >= p.min_loose_values:
                reasons.append(f"{loose} valores soltos em linhas próprias")
            if reasons:
                ctx.report.review(f"Pág. PDF {page.pdf_page}: possível tabela não reconhecida "
                                  f"({'; '.join(reasons[:3])})")
        return doc
