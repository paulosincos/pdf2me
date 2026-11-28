"""read_embedded_images - images embedded in the PDF itself, per page.

Used to (a) replace a Docling crop by the clean original illustration and
(b) recover illustrations Docling did not detect (engine export). Drops page
backgrounds, tiny images, decorative bands, images repeated on several pages
(frames) and box backgrounds. Port of v2 ``imagens_embutidas`` (PDF2MD.md §5.5).

Stores in ``ctx.intermediate.embedded``: {pdf page: [{img, aspect, used, box}]}.

Measured thresholds (2026-11-28): tape/paper contrast 10.5 x illustrations
49-90; shadows/tape uniformity 1.00 x illustrations 0.10-0.89; full-page
haunted house (92% of the page, uniformity 0.23) is kept.
"""

from __future__ import annotations

import hashlib

from ...pdf.drawing import image_boxes, spans_with_font, text_in_core
from ...step import Step, register
from ...vision.images import contrast, uniformity


@register
class ReadEmbeddedImages(Step):
    name = "read_embedded_images"
    phase = "process"
    engines = {"docling"}
    description = "Lê as imagens embutidas no PDF (originais limpas; recuperar o que o motor não viu)."
    params = {
        "max_repeat_pages": 3,       # same image on this many pages = frame/band: dropped
        "covered_share": 0.8,        # >= 80% covered by an image drawn later = lower layer
        "min_side_px": 120,
        "page_background_min_width": 1000,
        "page_aspect_tolerance": 0.05,
        "cover_page_share": 0.6,     # covers 60%+ of the page ...
        "cover_page_text": 30,       # ... with this much text on it = background
        "max_aspect": 4,             # longer than 4:1 = decorative band
        "min_contrast": 18,
        "box_background_text": 100,  # this much text over it = box background
        "max_uniformity": 0.95,
        "bleed_uniformity": 0.45,    # texture bleeding off the page (leather, frame)
    }

    def run(self, ctx, doc):
        st = ctx.intermediate
        st.embedded = self.read(ctx.reader, sorted(st.doc.pages.keys()))

    def read(self, reader, numbers):
        p = self.p
        raw, pages_by_hash = {}, {}
        for pg in numbers:
            try:
                page = reader.pages[pg - 1]
                page_aspect = float(page.mediabox.width) / float(page.mediabox.height)
                try:
                    boxes = image_boxes(page, strict=True)
                except Exception:
                    boxes = []
                images = list(page.images)
                if len(boxes) != len(images):
                    boxes = [None] * len(images)      # order does not match: no position
                items = []
                for im, box in zip(images, boxes):
                    h = hashlib.md5(im.data).hexdigest()
                    pages_by_hash.setdefault(h, set()).add(pg)
                    items.append((h, im, box))
                raw[pg] = (page_aspect, items)
            except Exception as error:
                print(f"  Aviso: não consegui ler as imagens da página {pg}: {error}")

        page_area, page_spans = {}, {}
        for pg in raw:
            try:
                mb = reader.pages[pg - 1].mediabox
                page_area[pg] = float(mb.width) * float(mb.height)
            except Exception:
                page_area[pg] = float("inf")
            try:
                page_spans[pg] = spans_with_font(reader.pages[pg - 1])
            except Exception:
                page_spans[pg] = []

        def covered_later(items, k):
            c = items[k][2]
            if not c:
                return False
            area = max(1e-6, (c[2] - c[0]) * (c[3] - c[1]))
            for _, _, d in items[k + 1:]:
                if not d:
                    continue
                ix = max(0.0, min(c[2], d[2]) - max(c[0], d[0]))
                iy = max(0.0, min(c[3], d[3]) - max(c[1], d[1]))
                if ix * iy >= p.covered_share * area:
                    return True
            return False

        result, seen = {}, set()
        for pg, (page_aspect, items) in raw.items():
            for k, (h, im, box) in enumerate(items):
                if h in seen or len(pages_by_hash[h]) >= p.max_repeat_pages:
                    continue
                if covered_later(items, k):
                    continue                                   # background layer under another image
                bleeds = box and (box[2] - box[0]) * (box[3] - box[1]) >= page_area[pg]
                try:
                    img = im.image
                except Exception:
                    continue
                w, hgt = img.size
                if min(w, hgt) < p.min_side_px:
                    continue
                aspect = w / hgt
                if w > p.page_background_min_width and abs(aspect - page_aspect) < p.page_aspect_tolerance * page_aspect:
                    continue                                   # full-page background
                if (box and (box[2] - box[0]) * (box[3] - box[1]) >= p.cover_page_share * page_area[pg]
                        and text_in_core(page_spans.get(pg), box) >= p.cover_page_text):
                    continue                                   # covers the page with text over it
                if max(w, hgt) / min(w, hgt) > p.max_aspect:
                    continue                                   # decorative band
                if contrast(img) < p.min_contrast:
                    continue                                   # almost uniform (tape, paper)
                if box and text_in_core(page_spans.get(pg), box) >= p.box_background_text:
                    continue                                   # box background: text over it
                uni = uniformity(img)
                if uni >= p.max_uniformity:
                    continue                                   # shadow/tape
                if bleeds and uni >= p.bleed_uniformity:
                    continue                                   # texture bleeding off the page
                seen.add(h)
                result.setdefault(pg, []).append({"img": img, "aspect": aspect, "used": False, "box": box})
        return result
