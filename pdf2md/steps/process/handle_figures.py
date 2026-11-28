"""handle_figures - decides, for every Docling figure: title banner (becomes a
heading), ornament (dropped), drawing (image saved) or transcription (text in
place of the image). When in doubt the image is kept. PDF2MD.md
§5.4-5.5, §5.20. Port of v2 ``tratar_ilustracoes``.

- ornaments: smaller than ``min_side_px`` or ``min_page_area`` of the page;
  box frame corners (small, no text, centre inside a box background;
  measured 80-90 px at scale 2, while credit logos are 110-115 px with text);
- drawings: the clean original embedded image replaces the Docling crop when
  same page, similar aspect and visual similarity >= 0.45 (soldier crop x
  original = 0.64; header x one of its pieces = -0.23);
- an image repeated ``repeat_ornament`` times or more becomes a single file;
- page-number ornaments (small figure whose only real text is the printed
  page number, Numenera) are dropped.

The transcriptions go to ``ctx.intermediate.transcriptions``, keyed by a
placeholder uri the export replaces.
"""

from __future__ import annotations

import urllib.parse
from pathlib import Path

from ...pdf.drawing import background_boxes, inside
from ...step import Step, register
from .detect_title_banners import figure_lines
from ...vision.images import similarity, to_png
from ...vision.reader import DRAWING, ocr_letters


def docling_description(picture) -> str:
    try:
        if picture.meta and picture.meta.description:
            return (picture.meta.description.text or "").strip()
    except AttributeError:
        pass
    try:  # older docling-core
        for annotation in picture.annotations or []:
            text = getattr(annotation, "text", "")
            if text:
                return text.strip()
    except AttributeError:
        pass
    return ""


def clear_description(picture) -> None:
    try:
        if picture.meta is not None:
            picture.meta.description = None
    except Exception:
        pass
    try:
        picture.annotations = []
    except Exception:
        pass


@register
class HandleFigures(Step):
    name = "handle_figures"
    phase = "process"
    engines = {"docling"}
    description = "Decide cada figura: título, ornamento, desenho (salvo) ou transcrição."
    params = {
        "min_side_px": 48,
        "min_page_area": 0.003,
        "repeat_ornament": 4,
        "frame_ornament_max_side": 100,
        "frame_ornament_max_letters": 2,
        "frame_ornament_margin": 15,
        "embedded_aspect_tolerance": 0.12,
        "embedded_min_similarity": 0.45,
        "page_number_max_side": 200,   # px; page-number ornaments measured 120-136 px
    }
    after = {"read_embedded_images", "detect_title_banners"}

    def run(self, ctx, doc):
        from docling_core.types.doc import ImageRef
        st, p, reader = ctx.intermediate, self.p, ctx.image_reader
        stats = st.stats
        stats.update({"salvas": 0, "transcritas": 0, "ornamentos ignorados": 0,
                      "duplicadas reaproveitadas": 0, "sem imagem": 0})
        box_cache = {}

        def ref(uri, size):
            return ImageRef(mimetype="image/png", dpi=144, size={"width": size[0], "height": size[1]},
                            uri=Path(uri))

        for k, (picture, img, h) in enumerate(st.figures):
            key = f"__transcricao_{k:05d}__"
            if img is None:
                picture.image = None
                stats["sem imagem"] += 1
                continue
            if k in st.banners:
                level, title = st.banners[k]
                clear_description(picture)
                st.transcriptions[key] = "#" * level + " " + title
                picture.image = ref(key, img.size)
                stats["títulos desenhados"] = stats.get("títulos desenhados", 0) + 1
                continue
            width, height = img.size
            if min(width, height) < p.min_side_px or st.relative_area(picture) < p.min_page_area:
                picture.image = None
                stats["ornamentos ignorados"] += 1
                continue
            if self.frame_ornament(ctx, picture, img, box_cache):
                picture.image = None
                stats["ornamentos de quadro ignorados"] = stats.get("ornamentos de quadro ignorados", 0) + 1
                continue
            if self.page_number_ornament(ctx, picture, img):
                picture.image = None
                stats["números de página ignorados"] = stats.get("números de página ignorados", 0) + 1
                continue
            page = st.page_of(picture)
            if k in st.recovered_text:
                description = DRAWING      # the text comes from the PDF; the image stays as art
                if st.recovered_text[k]:
                    stats["texto real recuperado"] = stats.get("texto real recuperado", 0) + 1
                else:
                    stats["com texto real já exportado"] = stats.get("com texto real já exportado", 0) + 1
            else:
                description = reader.read(img, stats, page, docling_description(picture))
            clear_description(picture)     # the description must not reach the output
            is_drawing = not reader.valid(description)
            original = self.match_embedded(st.embedded, page, img)
            if is_drawing and original is not None:
                img = original              # original illustration, without the page crop
                stats["trocadas pela original do PDF"] = stats.get("trocadas pela original do PDF", 0) + 1
            if is_drawing:
                info = st.hash_info[h]
                if info["file"] and info["n"] >= p.repeat_ornament:
                    name = info["file"]
                    stats["duplicadas reaproveitadas"] += 1
                else:
                    st.counter += 1
                    name = f"ilustracao_{st.counter:03d}.png"
                    st.image_dir.mkdir(parents=True, exist_ok=True)
                    to_png(img).save(st.image_dir / name, format="PNG")
                    info["file"] = name
                    stats["salvas"] += 1
                uri = f"{st.image_dir.name}/{name}"
                if st.recovered_text.get(k):
                    link = urllib.parse.quote(Path(uri).as_posix())
                    st.transcriptions[key] = f"![Image]({link})\n\n{st.recovered_text[k]}"
                    uri = key
                picture.image = ref(uri, (width, height))
            else:
                st.transcriptions[key] = description
                picture.image = ref(key, (width, height))
                stats["transcritas"] += 1
        print("Ilustrações: " + ", ".join(f"{k}: {v}" for k, v in stats.items()))

    def frame_ornament(self, ctx, picture, img, cache) -> bool:
        """Corner/edge decoration of a box: small, no text, centre inside (or on
        the edge of) a box background. No background box or no OCR: undecided
        (keeps the image)."""
        p, st = self.p, ctx.intermediate
        if not ctx.pdf_path or max(img.size) > p.frame_ornament_max_side:
            return False
        try:
            page = picture.prov[0].page_no
            bb = st.bbox_bottom_left(picture)
        except Exception:
            return False
        if page not in cache:
            try:
                cache[page] = background_boxes(ctx.reader.pages[page - 1])
            except Exception:
                cache[page] = []
        cx, cy = (bb.l + bb.r) / 2, (bb.b + bb.t) / 2
        if not any(inside(cx, cy, c, margin=p.frame_ornament_margin) for c in cache[page]):
            return False
        lines = ctx.ocr.lines(img)
        if lines is None:
            return False
        return ocr_letters(lines, ctx.services["images"]["min_triage_score"]) <= p.frame_ornament_max_letters

    def page_number_ornament(self, ctx, picture, img) -> bool:
        """Page number drawn over an ornament (Numenera "224", "276": 120-136 px
        wide at scale 2): small figure whose only real PDF text is the printed
        page number. Bigger figures with the number in a corner (Numenera PDF 28,
        a portrait with "27", 284x450) are kept."""
        if not ctx.pdf_path or max(img.size) > self.p.page_number_max_side:
            return False
        lines = figure_lines(ctx.reader, picture, ctx.intermediate)
        page = ctx.intermediate.page_of(picture)
        text = " ".join(l["text"] for l in lines).strip()
        return bool(page) and text == str(page - ctx.offset)

    def match_embedded(self, embedded, page, crop):
        """Unused embedded image of the same page, similar aspect AND visually
        similar to the Docling crop (avoids replacing a header made of several
        pieces by one of the pieces)."""
        aspect = crop.width / crop.height
        best, score = None, self.p.embedded_min_similarity
        for e in embedded.get(page, []):
            if e["used"] or abs(e["aspect"] - aspect) >= self.p.embedded_aspect_tolerance * aspect:
                continue
            try:
                sim = similarity(crop, e["img"])
            except Exception:
                continue
            if sim >= score:
                best, score = e, sim
        if best:
            best["used"] = True
            return best["img"]
        return None
