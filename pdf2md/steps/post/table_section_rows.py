"""table_section_rows - a table row with the same text in every cell (merged
cell in the PDF: "Corpo a Corpo - Leves" repeated in each column) becomes a
bold subtitle in the first cell. Port of v2 ``linhas_de_secao_em_tabelas``."""

from __future__ import annotations

import re

from ...step import Step, register


@register
class TableSectionRows(Step):
    name = "table_section_rows"
    phase = "post"
    view = "text"
    description = "Linha de tabela com a mesma célula repetida vira subtítulo em negrito."

    def run(self, ctx, doc):
        out, n = [], 0
        for line in doc.text.split("\n"):
            if line.startswith("|") and not re.match(r"^\|[\s:|-]+\|?$", line):
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                if len(cells) >= 2 and cells[0] and len(set(cells)) == 1:
                    line = f"| **{cells[0]}** |" + " |" * (len(cells) - 1)
                    n += 1
            out.append(line)
        if n:
            ctx.report.add(f"{n} linhas de seção em tabelas (célula mesclada repetida) viraram "
                           "subtítulo em negrito")
        doc.text = "\n".join(out)
        return doc
