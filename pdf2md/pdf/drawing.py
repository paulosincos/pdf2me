"""Where things are drawn on a PDF page (pypdf, page coordinates, origin at the
bottom left)."""

from __future__ import annotations

import re

Box = tuple  # (x0, y0, x1, y1)


def image_boxes(page, strict: bool = False) -> list[Box]:
    """Box of every image drawn on the page ("Do" of an /Im*), in drawing order.
    If the page cannot be parsed: raise (strict) or return what was found."""
    boxes = []

    def before(op, args, cm, tm):
        if op == b"Do" and args and str(args[0]).startswith("/Im"):
            xs = [cm[0] * u + cm[2] * v + cm[4] for u, v in ((0, 0), (1, 0), (0, 1), (1, 1))]
            ys = [cm[1] * u + cm[3] * v + cm[5] for u, v in ((0, 0), (1, 0), (0, 1), (1, 1))]
            boxes.append((min(xs), min(ys), max(xs), max(ys)))

    try:
        page.extract_text(visitor_operand_before=before)
    except Exception:
        if strict:
            raise
    return boxes


def background_boxes(page, min_side: float = 60, max_page_share: float = 0.6) -> list[Box]:
    """Image boxes that may be a floating box background: not tiny, not the
    whole page. Port of v2 ``_caixas_de_fundo``."""
    pw, ph = float(page.mediabox.width), float(page.mediabox.height)
    boxes = image_boxes(page)
    return [b for b in boxes if b[2] - b[0] >= min_side and b[3] - b[1] >= min_side
            and (b[2] - b[0]) * (b[3] - b[1]) < max_page_share * pw * ph]


def spans_with_font(page) -> list[tuple]:
    """[(x, y, font name, number of characters)] of the page text."""
    spans = []

    def visitor(text, cm, tm, font_dict, font_size):
        t = (text or "").strip()
        if not t:
            return
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        spans.append((x, y, str((font_dict or {}).get("/BaseFont", "?")), len(t)))

    try:
        page.extract_text(visitor_text=visitor)
    except Exception:
        pass
    return spans


def inside(x: float, y: float, box: Box, margin: float = 2) -> bool:
    return box[0] - margin <= x <= box[2] + margin and box[1] - margin <= y <= box[3] + margin


def font_family(font) -> str:
    """'/NDRPMY+BookAntiqua-Bold' -> 'bookantiqua'."""
    f = re.sub(r"^/?[A-Z]{6}\+", "", str(font).lstrip("/"))
    return re.split(r"[-,]", f)[0].lower()


def text_in_core(spans, box: Box, margin: float = 0.15) -> int:
    """Characters of PDF text in the central area of the box (without the edges,
    where text may just wrap around an illustration). A lot = background image."""
    if not spans:
        return 0
    x0, y0, x1, y1 = box
    dx, dy = (x1 - x0) * margin, (y1 - y0) * margin
    return sum(n for x, y, _, n in spans if x0 + dx <= x <= x1 - dx and y0 + dy <= y <= y1 - dy)
