"""split_jumped_text - a Docling text item that glues two blocks of different
columns ("- Broktar Hellpipes, anão bardo O povo mais numeroso em Arton…",
Tormenta 20 PDF 25: the signature at the foot of the left column + the
paragraph at the top of the right column). README.md, "Step rules".

Rule (conservative; the text is never changed, only a paragraph break added):
- the PDF text inside the item box (pypdf, start of each piece) is exactly the
  START of the item text, and the item has at least ``min_rest`` more compact
  characters;
- the rest starts, in the PDF, ABOVE the top of the item box (more than
  ``min_rise`` pt): the reading jumped up to another column; and
- the main font (most characters, style included) of the block in the box
  differs from the main font of the rest (signature/caption x body text). A paragraph
  that goes on at the top of the next column keeps the font (Tormenta 20 PDF
  24, 26, 28); when the box is only smaller than the paragraph (Numenera PDF
  101) the rest continues BELOW the box. Neither is split.
The item is split in two: the 1st keeps its label (list item, text), the rest
becomes a plain text item right after it. Each split goes to the report.
"""

from __future__ import annotations

import re

from ...pdf.drawing import inside
from ...step import Step, register
from ...text import compact, compact_map


def font_name(font) -> str:
    """'/KDXUFT+IowanOldStyle-Italic' -> 'IowanOldStyle-Italic' (style kept: the
    signature is the italic of the body font)."""
    return re.sub(r"^/?[A-Z]{6}\+", "", str(font).lstrip("/"))


def main_font(pieces) -> str:
    """Font with most characters among the pieces."""
    count = {}
    for q in pieces:
        count[q[3]] = count.get(q[3], 0) + len(compact(q[2]))
    return max(count, key=count.get) if count else ""


def page_pieces(page):
    """[(x, y, text, font name)] of the text pieces of a PDF page, in drawing order."""
    out = []

    def visitor(text, cm, tm, font_dict, font_size):
        if (text or "").strip():
            out.append((tm[4] * cm[0] + tm[5] * cm[2] + cm[4], tm[4] * cm[1] + tm[5] * cm[3] + cm[5], text,
                        font_name((font_dict or {}).get("/BaseFont", ""))))

    page.extract_text(visitor_text=visitor)
    return out


@register
class SplitJumpedText(Step):
    name = "split_jumped_text"
    phase = "process"
    engines = {"docling"}
    description = "Splits a text item that merged blocks of different columns."
    params = {"min_rest": 40, "min_rise": 6, "box_margin": 3, "probe": 20,
              "font_sample": 100}   # compact chars of the rest used to find its main font

    def run(self, ctx, doc):
        if not ctx.pdf_path or not hasattr(ctx.intermediate.doc, "insert_text"):
            return
        st, p, rep = ctx.intermediate, self.p, ctx.report
        cache = {}
        todo = []
        for item, _ in st.doc.iterate_items():
            text = getattr(item, "text", None)
            if not text or not item.prov or getattr(item, "label", None) == "picture":
                continue
            prov = item.prov[0]
            if prov.page_no not in cache:
                try:
                    pieces = page_pieces(ctx.reader.pages[prov.page_no - 1])
                except Exception:
                    pieces = []
                joined, owner = "", []
                for n, (_, _, t, _) in enumerate(pieces):
                    c = compact(t)
                    joined += c
                    owner += [n] * len(c)
                cache[prov.page_no] = (pieces, joined, owner)
            pieces, joined, owner = cache[prov.page_no]
            bb = st.bbox_bottom_left(item)
            box = (bb.l, bb.b, bb.r, bb.t)
            mine = [q for q in pieces if inside(q[0], q[1], box, margin=p.box_margin)]
            inner = compact("".join(q[2] for q in mine))
            ic, index = compact_map(text)
            if not inner or not ic.startswith(inner) or len(ic) - len(inner) < p.min_rest:
                continue
            probe = ic[len(inner):len(inner) + p.probe]
            at = joined.find(probe)
            if at < 0 or joined.find(probe, at + 1) >= 0:
                continue   # not found, or found twice: undecided
            y = pieces[owner[at]][1]
            if y <= bb.t + p.min_rise:
                continue   # the rest is below the box: same paragraph, smaller box
            # main font of each block (by characters): a paragraph going on in the next
            # column keeps it (Elfo, PDF 28), even if the rest starts with a reference in
            # italics ("(veja o" + "Capítulo 8: Recompensas). Algumas…", PDF 290)
            rest_pieces, size = [], 0
            for q in pieces[owner[at]:]:
                if size >= min(p.font_sample, len(ic) - len(inner)):
                    break
                rest_pieces.append(q)
                size += len(compact(q[2]))
            if main_font(mine) == main_font(rest_pieces):
                continue
            todo.append((item, index[len(inner)]))
        for item, cut in todo:
            first, rest = item.text[:cut].rstrip(), item.text[cut:].lstrip()
            item.text = first
            if getattr(item, "orig", None) is not None:
                item.orig = first
            from docling_core.types.doc import DocItemLabel
            st.doc.insert_text(sibling=item, label=DocItemLabel.TEXT, text=rest, orig=rest,
                               prov=item.prov[0], after=True)
            rep.review(f"PDF p. {item.prov[0].page_no}: text of another column split from the previous block: "
                       f"'…{first[-40:]}' ⟂ '{rest[:40]}…'")
