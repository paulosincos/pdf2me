"""handle_figures - decides, for every Docling figure: title banner (becomes a
heading), ornament (dropped), drawing (image saved) or transcription (text in
place of the image). When in doubt the image is kept. README.md,
"Step rules".

- ornaments: smaller than ``min_side_px`` or ``min_page_area`` of the page;
  box frame corners (small, no text, centre inside a box background;
  measured 80-90 px at scale 2, while credit logos are 110-115 px with text);
- drawings: the embedded image (collect_images) whose box overlaps the figure
  replaces the Docling crop: the original as drawn, or a render of the area
  when the image has text over it (``labels``), spreads over several pages
  (``page``) or the figure is made of several images (``montage``; the pieces
  are saved unlinked). No image: the crop, with the reason in the manifest;
- a second figure over the same image of the page (Docling split one
  illustration) is dropped;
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
    description = "Decides each figure: heading, ornament, drawing (saved) or transcription."
    params = {
        "min_side_px": 48,
        "min_page_area": 0.003,
        "frame_ornament_max_side": 100,
        "frame_ornament_max_letters": 2,
        "frame_ornament_margin": 15,
        "page_number_max_side": 200,   # px; page-number ornaments measured 120-136 px
        # figure x embedded image: share of the figure / of the visible image box
        # inside the other; either above match_min_cover = candidate
        "match_min_cover": 0.5,
        "montage_piece_cover": 0.8,    # images (2+) mostly inside the figure = pieces ...
        "montage_single_cover": 0.85,  # ... unless one image fills the figure alone
    }
    after = {"collect_images", "detect_title_banners"}

    def run(self, ctx, doc):
        from docling_core.types.doc import ImageRef
        st, p, reader = ctx.intermediate, self.p, ctx.image_reader
        files = st.image_files
        stats = st.stats
        stats.update({"saved": 0, "transcribed": 0, "ornaments ignored": 0,
                      "duplicates reused": 0, "no image": 0})
        box_cache = {}
        st.images_used = set()            # (image id, page) placed through a Docling figure

        def ref(uri, size, mimetype="image/webp"):
            return ImageRef(mimetype=mimetype, dpi=144, size={"width": size[0], "height": size[1]},
                            uri=Path(uri))

        for k, (picture, img, h) in enumerate(st.figures):
            key = f"__transcricao_{k:05d}__"
            if img is None:
                picture.image = None
                stats["no image"] += 1
                continue
            if k in st.banners:
                level, title = st.banners[k]
                clear_description(picture)
                st.transcriptions[key] = "#" * level + " " + title
                picture.image = ref(key, img.size)
                stats["drawn headings"] = stats.get("drawn headings", 0) + 1
                continue
            width, height = img.size
            if min(width, height) < p.min_side_px or st.relative_area(picture) < p.min_page_area:
                picture.image = None
                stats["ornaments ignored"] += 1
                continue
            if self.frame_ornament(ctx, picture, img, box_cache):
                picture.image = None
                stats["box ornaments ignored"] = stats.get("box ornaments ignored", 0) + 1
                continue
            if self.page_number_ornament(ctx, picture, img):
                picture.image = None
                stats["page numbers ignored"] = stats.get("page numbers ignored", 0) + 1
                continue
            page = st.page_of(picture)
            if k in st.recovered_text:
                description = DRAWING      # the text comes from the PDF; the image stays as art
                if st.recovered_text[k]:
                    stats["real text recovered"] = stats.get("real text recovered", 0) + 1
                else:
                    stats["real text already exported"] = stats.get("real text already exported", 0) + 1
            else:
                description = reader.read(img, stats, page, docling_description(picture))
            clear_description(picture)     # the description must not reach the output
            is_drawing = not reader.valid(description)
            if is_drawing:
                match = self.match_image(st, picture)
                if match and match["kind"] == "duplicate":
                    picture.image = None
                    stats["split figures dropped"] = stats.get("split figures dropped", 0) + 1
                    ctx.report.add(f"PDF p. {page}: figure over an image already placed "
                                   f"({st.images.names[match['iid']]}); dropped")
                    continue
                before = len(files.entries)
                file = self.save(st, picture, img, h, page, match)
                kind = match["kind"] if match else "crop"
                stats[f"saved: {kind}"] = stats.get(f"saved: {kind}", 0) + 1
                if len(files.entries) == before:
                    stats["duplicates reused"] += 1
                else:
                    stats["saved"] += 1
                uri = files.uri(file)
                if st.recovered_text.get(k):
                    link = urllib.parse.quote(Path(uri).as_posix())
                    st.transcriptions[key] = f"![Image]({link})\n\n{st.recovered_text[k]}"
                    uri = key
                picture.image = ref(uri, (width, height), files.mimetype(file))
            else:
                # text read from the figure; an embedded illustration under it is
                # kept too (above the text): nothing kept by the pre-triage is lost
                match = self.match_image(st, picture)
                if match and match["kind"] != "duplicate":
                    file = self.save(st, picture, img, h, page, match)
                    link = urllib.parse.quote(files.uri(file))
                    description = f"![Image]({link})\n\n{description}"
                    stats["transcribed with the image"] = stats.get("transcribed with the image", 0) + 1
                st.transcriptions[key] = description
                picture.image = ref(key, (width, height))
                stats["transcribed"] += 1
        print("Figures: " + ", ".join(f"{k}: {v}" for k, v in stats.items()))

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

    def save(self, st, picture, img, digest, page, match) -> str:
        """File linked for a drawing: the original, a render or the crop."""
        files, images = st.image_files, st.images
        if match is None:
            box = None
            try:
                bb = st.bbox_bottom_left(picture)
                box = (bb.l, bb.b, bb.r, bb.t)
            except Exception:
                pass
            under = sorted({images.decision(iid)[1] for iid, use in images.uses_on(page)
                            if box and _area(_clip(use.box, None, box)) > 0.25 * _area(box)})
            why = (f"only discarded images under it ({', '.join(under)})" if under
                   else "no embedded image under it (vector art or text)")
            return files.crop(img, page, box, digest, why=why)
        kind, iid = match["kind"], match.get("iid")
        for piece in match["pieces"]:
            st.images_used.add((piece, page))
        if kind == "original":
            return files.original(iid)
        if kind == "montage":
            for piece in match["pieces"]:
                files.original(piece, linked=False)
            return files.render("montage", page, match["box"])
        files.original(iid, linked=False)            # labels / page: the clean original, unlinked
        return files.render(kind, page, match["box"], iid)

    def match_image(self, st, picture):
        """Embedded image(s) under a Docling figure, by overlap of the boxes:
        {kind: original|labels|page|montage|duplicate, iid, pieces, box} or None."""
        images, p = st.images, self.p
        try:
            page = picture.prov[0].page_no
            bb = st.bbox_bottom_left(picture)
        except Exception:
            return None
        fig = (bb.l, bb.b, bb.r, bb.t)
        size = images.inv.page_size.get(page)
        if not size or _area(fig) <= 0:
            return None
        candidates = []
        for iid, use in images.uses_on(page):
            if not images.wanted(iid):
                continue
            box = _clip(use.box, size)
            inter = _area(_clip(box, None, fig))
            if inter <= 0 or _area(box) <= 0:
                continue
            cover_fig, cover_img = inter / _area(fig), inter / _area(box)
            if cover_fig >= p.match_min_cover or cover_img >= p.match_min_cover:
                candidates.append((iid, box, cover_fig, cover_img))
        if not candidates:
            return None
        fresh = [c for c in candidates if (c[0], page) not in st.images_used]
        if not fresh:
            return {"kind": "duplicate", "iid": candidates[0][0], "pieces": [], "box": fig}
        best = max(fresh, key=lambda c: (min(c[2], c[3]), c[2]))
        pieces = [c for c in fresh if c[3] >= p.montage_piece_cover]
        if len(pieces) >= 2 and best[2] < p.montage_single_cover:
            return {"kind": "montage", "iid": None, "pieces": [c[0] for c in pieces], "box": fig}
        iid, box = best[0], best[1]
        reason = images.decision(iid)[1]
        kind = {"labels": "labels", "spread": "page"}.get(reason, "original")
        return {"kind": kind, "iid": iid, "pieces": [iid], "box": box}


def _area(box) -> float:
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def _clip(box, size, other=None):
    """Box clipped to the page (``size``) or to another box."""
    if other is not None:
        return (max(box[0], other[0]), max(box[1], other[1]), min(box[2], other[2]), min(box[3], other[3]))
    return (max(0.0, box[0]), max(0.0, box[1]), min(size[0], box[2]), min(size[1], box[3]))
