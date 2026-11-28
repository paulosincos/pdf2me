"""join_split_paragraphs - a paragraph ending without final punctuation ("…um
grupo de") joined with the next one starting in lowercase ("bandidos …"),
even across a page marker. Skipped page markers go AFTER the joined paragraph:
the page cited stays the one where the paragraph starts. Box text (⟦Qn⟧) only
joins inside the same box. Before joining, the PDF text must show the two
parts in sequence (avoids joining text the engine put out of order). Port of
v2 ``unir_paragrafos`` (PDF2MD.md §5.18).
"""

from __future__ import annotations

import re

from ...document import RE_PAGE_MARKER
from ...pdf.text import neighbors_in_pdf
from ...step import Step, register
from ...text import RE_BOX_MARK
from .join_split_list_items import RE_LOWER_START, RE_OPEN_END

RE_STRUCTURE = re.compile(r"^(#|\||-\s|\*\s|\d+[.)]\s|>|!\[|`|<|\$\$|---)")


def plain_paragraph(block: str) -> bool:
    return "\n" not in block.strip() and not RE_STRUCTURE.match(block.strip())


@register
class JoinSplitParagraphs(Step):
    name = "join_split_paragraphs"
    phase = "post"
    view = "text"
    description = "Junta parágrafos partidos por quebra de página ou coluna."
    params = {"min_length": 30, "check_snippet": 20, "max_distance": 250}
    uses = {"pdf_text"}
    after = {"join_split_list_items", "collapse_blank_lines"}

    def run(self, ctx, doc):
        pdf_text = ctx.data["pdf_text"]
        blocks = re.split(r"\n{2,}", doc.text)
        out, n, across_pages, joined, refused = [], 0, 0, [], []
        i = 0
        while i < len(blocks):
            current = blocks[i]
            while True:
                m_q = RE_BOX_MARK.search(current)
                text = RE_BOX_MARK.sub("", current).rstrip()
                last = text.split("\n")[-1]
                # plain paragraph, or a list whose LAST item is open
                is_list = all(re.match(r"-\s", l) for l in text.split("\n"))
                if not ((plain_paragraph(text) or is_list) and len(last) >= self.p.min_length
                        and RE_OPEN_END.search(last)):
                    break
                j, markers = i + 1, []
                while j < len(blocks) and RE_PAGE_MARKER.match(blocks[j].strip()):
                    markers.append(blocks[j].strip())
                    j += 1
                if j >= len(blocks):
                    break
                nxt = blocks[j]
                m_q2 = RE_BOX_MARK.search(nxt)
                nxt_text = RE_BOX_MARK.sub("", nxt).strip()
                same_box = (m_q.group(1) if m_q else None) == (m_q2.group(1) if m_q2 else None)
                if not (same_box and plain_paragraph(nxt_text) and RE_LOWER_START.match(nxt_text)):
                    break
                if pdf_text is not None and not neighbors_in_pdf(
                        pdf_text, last, nxt_text, self.p.check_snippet, self.p.max_distance):
                    refused.append(f"  …{last[-45:]} ⟂ {nxt_text[:45]}…")
                    break
                current = text + " " + nxt.strip()
                n += 1
                joined.append(f"  …{last[-45:]} ⟂ {nxt_text[:45]}…"
                              + (f" (através de {markers[0].strip('`')})" if markers else ""))
                if markers:
                    across_pages += 1
                    blocks[j + 1:j + 1] = markers      # reappear right after the joined paragraph
                i = j
            out.append(current)
            i += 1
        rep = ctx.report
        if n:
            rep.review(f"{n} parágrafos partidos foram unidos ({across_pages} através de "
                       "quebra de página; o marcador de página foi para depois do parágrafo):")
            for item in joined:
                rep.add(item)
        if refused:
            rep.review(f"{len(refused)} possíveis parágrafos partidos NÃO foram unidos "
                       "(no PDF as partes não estão em sequência; pode ser texto fora de ordem):")
            for item in refused:
                rep.add(item)
        doc.text = "\n\n".join(out)
        return doc
