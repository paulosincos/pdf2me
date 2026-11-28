"""detect_title_banners - titles drawn over art ("COMEÇANDO", "CAPÍTULO UM /
PERSONAGENS", "ANCESTRALIDADES") that Docling treats as a figure, and real
PDF text swallowed by a figure (paragraph, speech balloon). PDF2MD.md
§5.14-5.15. Port of v2 ``detectar_faixas``.

Rule agreed with the user: never mix real text and text in an image.

1. Real PDF text inside the figure: a short one becomes the title (level from
   the bookmark, else from the figure size); a long one that Docling did not
   export is recovered as text (the art stays as an image). OCR is not used
   to read it; it only tells which real lines are visible.
2. No text in the PDF: OCR reads the figure; it becomes a title only if the
   same banner model (size ±8%) repeats 3+ times, or the text matches a
   bookmark. Without a bookmark only wide banners (2.5:1) count: signs
   ("WELCOME TO DODGE", 2:1) and square logos repeat but are not titles.

Stores ``ctx.intermediate.banners`` and ``ctx.intermediate.recovered_text``.
"""

from __future__ import annotations

import re

from ...pdf.drawing import inside
from ...step import Step, register
from ...text import compact, similar
from ..pre.detect_repeated_lines import repeated_key


def figure_lines(reader, picture, st):
    """[{text, x, col, y_neg}] of the PDF lines inside the figure box, in reading order."""
    try:
        prov = picture.prov[0]
        bb = st.bbox_bottom_left(picture)
        page = reader.pages[prov.page_no - 1]
    except Exception:
        return []
    box = (bb.l, bb.b, bb.r, bb.t)
    middle = (bb.l + bb.r) / 2
    try:
        page_width = float(page.mediabox.width)
    except Exception:
        page_width = 0
    lines = {}

    def visitor(text, cm, tm, font_dict, font_size):
        t = (text or "").strip()
        if not t:
            return
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        if inside(x, y, box):
            # wide box over two columns: read the whole left column before the right one
            col = 1 if page_width and box[2] - box[0] > 0.45 * page_width and x >= middle - 5 else 0
            lines.setdefault((col, -round(y)), []).append((x, t))

    try:
        page.extract_text(visitor_text=visitor)
    except Exception:
        return []
    return [{"text": " ".join(t for _, t in sorted(v)), "x": min(x for x, _ in v), "col": col,
             "y_neg": y_neg} for (col, y_neg), v in sorted(lines.items())]


def _is_repeated(text, repeated_keys):
    key = repeated_key(text)
    return any(key in c or c in key for c in repeated_keys)


def format_real_text(lines, repeated_keys=()):
    """PDF lines -> paragraphs: new paragraph at a first-line indent (after the
    end of a sentence), at a larger vertical gap and around titles (short
    uppercase line)."""
    lines = [l for l in lines if re.search(r"[^\W\d_]", l["text"])
             and not _is_repeated(l["text"], repeated_keys)]
    if not lines:
        return ""
    margin = {}
    for l in lines:
        margin[l["col"]] = min(margin.get(l["col"], l["x"]), l["x"])
    gaps = sorted(b["y_neg"] - a["y_neg"] for a, b in zip(lines, lines[1:])
                  if a["col"] == b["col"] and b["y_neg"] > a["y_neg"])
    normal = gaps[len(gaps) // 2] if gaps else 0

    def is_title(t):
        letters = [c for c in t if c.isalpha()]
        return len(t) <= 40 and bool(letters) and all(c.isupper() for c in letters) and not t.endswith(".")

    blocks, current, prev = [], [], None
    for l in lines:
        t = l["text"]
        new = (prev is None or is_title(t) or is_title(prev["text"])
               # indent counts only after the end of a sentence: wrapped text changes margin
               or (l["x"] > margin[l["col"]] + 4 and re.search(r"[.!?:”\"]$", prev["text"]))
               or (l["col"] == prev["col"] and normal and l["y_neg"] - prev["y_neg"] > 1.6 * normal))
        if new and current:
            blocks.append(current)
            current = []
        current.append(t)
        prev = l
    if current:
        blocks.append(current)
    out = []
    for b in blocks:
        text = " ".join(b)
        text = re.sub(r"(\w)- (\w)", lambda m: m.group(1) + m.group(2), text)   # "dese- jar"
        text = re.sub(r"\s+", " ", text).strip()
        out.append(f"## {text}" if len(b) == 1 and is_title(text) else text)
    return "\n\n".join(out)


def banner_text(ocr, img, *, raw=False, min_score=0.9, max_chars=60):
    """Short sharp text read by OCR, or "" if the image does not look like a title.
    raw=True: all the text read, unfiltered."""
    lines = ocr.lines(img)
    if not lines:
        return ""
    if raw:
        return " ".join(t for t, _ in lines)
    pieces = [t.strip() for t, s in lines if s >= min_score and sum(c.isalpha() for c in t) >= 2]
    # "CRIANDO H" + "HERÓIS E HEROÍNAS": lone letter repeated at the start of the next piece
    for k in range(len(pieces) - 1):
        m = re.search(r"\s(\w)$", pieces[k])
        if m and pieces[k + 1].startswith(m.group(1)):
            pieces[k] = pieces[k][:m.start()]
    text = " ".join(pieces)
    text = re.sub(r"(?<=\s)0(?=\s)|^0(?=\s)", "O", text)       # "PARA 0 OESTE" -> "PARA O OESTE"
    if not text or len(text) > max_chars or len(pieces) > 3:
        return ""
    if sum(c.isalpha() for c in text) < 4 or re.search(r"[\"“”.!?,;]", text):
        return ""   # quotes and sentences are not titles
    return text


@register
class DetectTitleBanners(Step):
    name = "detect_title_banners"
    phase = "process"
    engines = {"docling"}
    description = "Títulos desenhados sobre imagem viram texto; texto real engolido por figura é recuperado."
    params = {
        "min_side_px": 48,
        "min_real_letters": 40,     # this much real text inside the figure = recover it as text
        "max_real_lines": 5,        # more real text than this = box/balloon, not a title
        "max_title_chars": 60,
        "max_title_lines": 3,
        "min_ocr_score": 0.9,
        "min_repeats": 3,           # same banner model in 3+ figures
        "size_tolerance": 0.08,
        "chapter_area": 0.10,       # banner with 10%+ of the page = chapter opening (#)
        "min_aspect_without_bookmark": 2.5,
    }
    uses = {"bookmarks", "repeated_lines"}

    def run(self, ctx, doc):
        st, p, rep = ctx.intermediate, self.p, ctx.report
        reader = ctx.reader if ctx.pdf_path else None
        bookmarks = ctx.data["bookmarks"] or []
        repeated_keys = [r[1] for r in ctx.data["repeated_lines"] or []]
        exported = {}   # texts Docling already exported, per page (do not duplicate)
        for item, _ in st.doc.iterate_items():
            if getattr(item, "text", None) and item.prov:
                exported.setdefault(item.prov[0].page_no, set()).add(compact(item.text))
        candidates, banners, recovered = {}, {}, {}
        figures = st.figures

        def bookmark_for(text, page):
            return next((b for b in bookmarks if b.pdf_page in (page, (page or 0) + 1)
                         and similar(text, b.title)), None)

        def level_for(b, picture):
            return b.level if b else (1 if st.relative_area(picture) >= p.chapter_area else 2)

        for k, (picture, img, _h) in enumerate(figures):
            if img is None or min(img.size) < p.min_side_px:
                continue
            # 1st: REAL PDF text inside the figure, without running headers/watermarks
            real = [l["text"] for l in figure_lines(reader, picture, st)] if reader else []
            real = [l for l in real if re.search(r"[^\W\d_]", l) and not _is_repeated(l, repeated_keys)]
            letters = sum(c.isalpha() for l in real for c in l)
            if letters >= p.min_real_letters:
                page = picture.prov[0].page_no
                already = sum(1 for l in real if any(compact(l) in e for e in exported.get(page, ())))
                if already < 0.5 * len(real):
                    missing = [l for l in figure_lines(reader, picture, st)
                               if not any(compact(l["text"]) in e for e in exported.get(page, ()))]
                    text = format_real_text(missing, repeated_keys)
                    if text:
                        recovered[k] = text
            if len(real) > p.max_real_lines or len(" ".join(real)) > 2 * p.max_title_chars:
                continue   # a lot of real text over the image: box/balloon, not a title (no OCR)
            if len(real) > 1:
                # text hidden under the art: OCR only confirms which real lines are visible
                visible = compact(banner_text(ctx.ocr, img, raw=True))
                if visible:
                    seen = [l for l in real if compact(l) and compact(l) in visible]
                    real = seen or real
            if real:
                text = re.sub(r"\s+", " ", " ".join(real)).strip()
                page = picture.prov[0].page_no
                if (len(text) <= p.max_title_chars and len(real) <= p.max_title_lines
                        and sum(c.isalpha() for c in text) >= 3
                        and not text[0].islower() and not re.search(r"[.,;:!?\"”]$", text)
                        and compact(text) not in exported.get(page, set())
                        # the figure box got only the 1st line of an exported title
                        # (Livro de Regras PDF 19: "ARQUÉTIPOS DO" of "…DO VELHO OESTE")
                        and not any(e.startswith(compact(text)) and len(e) <= 2 * p.max_title_chars
                                    for e in exported.get(page, ()))):
                    b = next((b for b in bookmarks if b.pdf_page in (page, page + 1)
                              and similar(text, b.title)), None)
                    level = level_for(b, picture)
                    banners[k] = (level, text)
                    recovered.pop(k, None)   # it was only the title
                    rep.add(f"Pág. PDF {page}: título sobre imagem, texto do PDF  '{'#' * level} {text}'"
                            + (f" (marcador '{b.title}')" if b else ""))
                continue   # there is real text: never OCR this figure
            # 2nd: image without text in the PDF -> OCR
            text = banner_text(ctx.ocr, img, min_score=p.min_ocr_score, max_chars=p.max_title_chars)
            if text:
                candidates[k] = (img.size, text)
        tol = p.size_tolerance
        for k, ((w, h), text) in candidates.items():
            same = sum(1 for (w2, h2), _ in candidates.values()
                       if abs(w2 - w) <= tol * w and abs(h2 - h) <= tol * h)
            picture = figures[k][0]
            page = st.page_of(picture)
            b = bookmark_for(text, page)
            if same < p.min_repeats and not b:
                continue
            if not b and (w / h < p.min_aspect_without_bookmark or text[0].islower() or "-" in text):
                continue
            level = level_for(b, picture)
            banners[k] = (level, text)
            origin = f"marcador '{b.title}'" if b else f"modelo de faixa repetido {same}x"
            rep.add(f"Pág. PDF {page}: título desenhado lido por OCR  '{'#' * level} {text}' ({origin})")
        for k, text in recovered.items():
            rep.review(f"Pág. PDF {figures[k][0].prov[0].page_no}: texto do PDF engolido por figura, "
                       f"recuperado (confira parágrafos): '{text[:60]}...'")
        st.banners, st.recovered_text = banners, recovered
