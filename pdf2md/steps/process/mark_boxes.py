"""mark_boxes - marks the Docling text items that belong to a floating box
(sidebar) with ⟦Qn⟧; ``box_callouts`` turns them into callouts at the end.
The text is NOT moved. PDF2MD.md §5.6. Port of v2 ``marcar_quadros``.

Conservative rule: a group of items is a box when
(a) every item is INSIDE one background image (the largest one containing it;
    boxes are often several stacked images: shadow, paper, tape), and
(b) the group has enough text (excludes title bands), and
(c) its FIRST item is a title in a font family other than the body's (box
    title fonts) or a Docling section header, and
(d) the items are contiguous in the reading order;
or when a title of the group is a "[Title]" bookmark of the PDF.
(Box bodies usually use the SAME font as the main text; only the title differs.)
"""

from __future__ import annotations

from collections import Counter

from ...pdf.drawing import background_boxes, font_family, inside, spans_with_font
from ...step import Step, register
from ...text import BOX_MARK, RE_BOX_MARK, compact


@register
class MarkBoxes(Step):
    name = "mark_boxes"
    phase = "process"
    engines = {"docling"}
    description = "Marca o texto de quadros flutuantes (viram callouts no fim)."
    params = {"min_chars": 150, "max_title_chars": 80, "min_title_font_chars": 3,
              "containment_margin": 4}
    uses = {"bookmarks"}
    after = {"handle_figures"}

    def run(self, ctx, doc):
        n = self.mark(ctx)
        if n:
            print(f"Quadros flutuantes detectados: {n} (marcados como callout; veja o relatório)")

    def mark(self, ctx) -> int:
        st, p = ctx.intermediate, self.p
        ddoc, reader = st.doc, ctx.reader
        side_titles = {compact(b.title) for b in ctx.data["bookmarks"] or [] if b.side}
        boxes, spans, font_total = {}, {}, Counter()
        for pg in sorted(ddoc.pages.keys()):
            try:
                page = reader.pages[pg - 1]
            except IndexError:
                continue
            boxes[pg] = background_boxes(page)
            spans[pg] = spans_with_font(page)
            for _, _, font, n in spans[pg]:
                font_total[font] += n
        if not font_total:
            return 0
        body_family = font_family(font_total.most_common(1)[0][0])

        groups, order = {}, {}
        for item, _ in ddoc.iterate_items():
            if not getattr(item, "text", None) or not getattr(item, "prov", None):
                continue
            label = str(getattr(item, "label", ""))
            if "table" in label or "picture" in label or "page_" in label:
                continue
            pg = item.prov[0].page_no
            order[id(item)] = (len(order), pg)
            if not boxes.get(pg):
                continue
            try:
                bb = st.bbox_bottom_left(item)
            except Exception:
                continue
            m = p.containment_margin
            containing = [(k, c) for k, c in enumerate(boxes[pg])
                          if inside(bb.l, bb.b, c, m) and inside(bb.r, bb.t, c, m)]
            if not containing:
                continue
            index = max(containing, key=lambda kc: (kc[1][2] - kc[1][0]) * (kc[1][3] - kc[1][1]))[0]
            fonts = Counter()
            for x, y, font, n in spans.get(pg, []):
                if bb.l - 2 <= x <= bb.r + 2 and bb.b - 4 <= y <= bb.t + 4:
                    fonts[font] += n
            groups.setdefault((pg, index), []).append((item, fonts, label))

        count = 0
        for (pg, _), items in sorted(groups.items(), key=lambda kv: kv[0]):
            items.sort(key=lambda t: order[id(t[0])][0])
            total = sum(max(len(i.text), sum(f.values())) for i, f, _ in items)
            first, first_fonts, first_label = items[0]
            short = len(first.text) < p.max_title_chars
            title_font = short and any(font_family(f) != body_family and n >= p.min_title_font_chars
                                       for f, n in first_fonts.items())
            title_docling = short and ("section_header" in first_label or first_label.endswith("title"))
            positions = [order[id(i)][0] for i, _, _ in items]
            contiguous = positions[-1] - positions[0] + 1 == len(positions)
            by_bookmark = any(compact(i.text) in side_titles for i, _, _ in items
                              if len(i.text) < p.max_title_chars)
            by_background = total >= p.min_chars and contiguous and (title_font or title_docling)
            if not (by_bookmark or by_background):
                continue
            count += 1
            texts = " ".join(i.text for i, _, _ in items)
            for item, _, _ in items:
                item.text = item.text + BOX_MARK.format(count)   # at the end: keeps headings/tables intact
            if by_bookmark:
                reason = "marcador [..] do PDF"
            else:
                reason = "fundo + título em fonte própria" if title_font else "fundo + título do Docling"
            ctx.report.review(f"Pág. PDF {pg}: quadro detectado ({reason}): "
                              f"'{RE_BOX_MARK.sub('', texts)[:70]}…'")
        return count
