"""join_split_list_items - a list item ending without punctuation ("- Armadura
+4: A barata tem uma") joined with the NEXT item starting in lowercase ("-
concha dura."), its continuation split by the engine. A next item in uppercase
is not joined: "…ou" + "Escolher uma Vantagem" are different options. Same PDF
check as join_split_paragraphs. Port of v2 ``unir_itens_partidos`` (PDF2MD.md §5.21).

Measured: 56 joins in the regression, none wrong (2026-11-28).
"""

from __future__ import annotations

import re

from ...pdf.text import neighbors_in_pdf
from ...step import Step, register
from ...text import RE_BOX_MARK

RE_ITEM = re.compile(r"^(\s*(?:> )?)[-*]\s+(.*)$")
RE_OPEN_END = re.compile(r"[a-zà-úA-ZÀ-Ú0-9,]$")
RE_LOWER_START = re.compile(r"^[a-zà-ú]")
RE_UPPER_START = re.compile(r"^[A-ZÀ-Ú]")
RE_NAME_LABEL = re.compile(r"^[A-ZÀ-Ú][^:]{1,40}:\s+\S")   # "Destemido: Imune a…"


@register
class JoinSplitListItems(Step):
    name = "join_split_list_items"
    phase = "post"
    view = "text"
    description = "Junta item de lista partido ao item anterior (continuação em minúscula)."
    params = {
        "min_item_length": 15,   # "- Tamanho 2: Gado pesa mais de meia" (35); "- 2" of a broken table stays
        "check_snippet": 20,     # compact characters of the end of A / start of B searched in the PDF
        "max_distance": 250,     # B must start within this many characters after A in the PDF text
        # continuation in UPPERCASE ("- Destemido: Imune a Medo e" + "- Intimidar."):
        # A is "Name: text" ending open, B is short, has no ":" and ends in "."
        # (§5.21). Off until measured/approved.
        "uppercase_continuation": False,
        "uppercase_max_length": 40,
    }
    uses = {"pdf_text"}
    after = {"collapse_blank_lines"}

    def run(self, ctx, doc):
        pdf_text = ctx.data["pdf_text"]
        out, joined, refused, upper = [], [], [], []
        for line in doc.text.split("\n"):
            prev = out[-1] if out else ""
            m_a, m_b = RE_ITEM.match(prev), RE_ITEM.match(line)
            base = (m_a and m_b and m_a.group(1) == m_b.group(1)
                    and len(m_a.group(2)) >= self.p.min_item_length
                    and RE_OPEN_END.search(m_a.group(2).rstrip())
                    and not RE_BOX_MARK.search(prev + line))
            is_upper = bool(base and self.p.uppercase_continuation
                            and not RE_LOWER_START.match(m_b.group(2))
                            and RE_NAME_LABEL.match(m_a.group(2))
                            and RE_UPPER_START.match(m_b.group(2))
                            and len(m_b.group(2).strip()) <= self.p.uppercase_max_length
                            and ":" not in m_b.group(2)
                            and m_b.group(2).rstrip().endswith("."))
            if base and (RE_LOWER_START.match(m_b.group(2)) or is_upper):
                end, start = m_a.group(2).rstrip(), m_b.group(2).strip()
                if pdf_text is not None and not neighbors_in_pdf(
                        pdf_text, end, start, self.p.check_snippet, self.p.max_distance):
                    refused.append(f"  …{end[-45:]} ⟂ {start[:45]}…")
                else:
                    out[-1] = prev.rstrip() + " " + start
                    joined.append(f"  …{end[-45:]} ⟂ {start[:45]}…")
                    if is_upper:
                        upper.append(f"  …{end[-45:]} ⟂ {start[:45]}…")
                    continue
            out.append(line)
        rep = ctx.report
        if joined:
            rep.review(f"{len(joined)} itens de lista partidos foram unidos ao item anterior:")
            for item in joined:
                rep.add(item)
        if upper:
            rep.review(f"{len(upper)} das uniões acima têm a continuação em MAIÚSCULA "
                       "(item 'Nome: texto' + item curto terminado em ponto):")
            for item in upper:
                rep.add(item)
        if refused:
            rep.review(f"{len(refused)} possíveis itens de lista partidos NÃO foram unidos "
                       "(no PDF as partes não estão em sequência):")
            for item in refused:
                rep.add(item)
        doc.text = "\n".join(out)
        return doc
