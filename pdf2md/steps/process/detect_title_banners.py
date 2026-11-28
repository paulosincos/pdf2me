"""detect_title_banners - titles drawn over art ("COMEÇANDO", "CAPÍTULO UM /
PERSONAGENS", "ANCESTRALIDADES") that Docling treats as a figure, and real
PDF text swallowed by a figure (paragraph, speech balloon). PDF2MD.md
§5.14-5.15. Port of v2 ``detectar_faixas``.

Rule agreed with the user: never mix real text and text in an image.

1. Real PDF text inside the figure: a short one becomes the title (level from
   the bookmark, else from the figure size). Lines Docling did not export are
   put back in the paragraph that lost them when the PDF shows exactly where
   (splice_into_items), else recovered below the image; the art stays as an
   image and is never transcribed. OCR is not used to read real text; it only
   tells which real lines of a title are visible.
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
from ...headings import is_fake_heading
from ...text import compact, compact_map, similar
from ..pre.detect_repeated_lines import repeated_key


def figure_lines(reader, picture, st, duplicate_tolerance=1.0):
    """[{text, x, col, y_neg}] of the PDF lines inside the figure box, in reading order.

    A piece of text identical to one already read at the same position (within
    ``duplicate_tolerance`` pt) is skipped: some PDFs draw captions twice
    (outline + fill; Tormenta 20 PDF 25: "Vallen e Drikka. Vallen e Drikka.")."""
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
    lines, seen = {}, {}

    def visitor(text, cm, tm, font_dict, font_size):
        t = (text or "").strip()
        if not t:
            return
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        if inside(x, y, box):
            same = seen.setdefault(t, [])
            if any(abs(x - x0) <= duplicate_tolerance and abs(y - y0) <= duplicate_tolerance
                   for x0, y0 in same):
                return   # the same text drawn twice in the same place
            same.append((x, y))
            # wide box over two columns: read the whole left column before the right one
            col = 1 if page_width and box[2] - box[0] > 0.45 * page_width and x >= middle - 5 else 0
            lines.setdefault((col, -round(y)), []).append((x, text.replace("\n", " ")))

    try:
        page.extract_text(visitor_text=visitor)
    except Exception:
        return []

    def join(pieces):
        # sort by x only: pieces with the same x keep the drawing order (sorting by the
        # text put "Você é peri-" before "redrimm." in Tormenta 20 PDF 26). Pieces with
        # the same x continue each other ("Rei" + "-"): glued as they are, the spaces
        # are in the pieces themselves
        out, last = "", None
        for x, t in sorted(pieces, key=lambda e: e[0]):
            out += t if last is not None and abs(x - last) < 0.01 else " " + t
            last = x
        return re.sub(r"\s+", " ", out).strip()

    return [{"text": join(v), "x": min(x for x, _ in v), "col": col, "y_neg": y_neg}
            for (col, y_neg), v in sorted(lines.items())]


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
               # another column (the line goes back up the page): never glue the two
               or l["col"] != prev["col"]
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


def ends_in_number(text):
    """"Montante 5 shins", "Criação, p.117", "$400": a table row or a page
    reference, not a title (Numenera PDF 97 and 275). "CAPÍTULO 1", "PARTE 2"
    are chapter labels, not refused."""
    if re.match(r"(?i)^(cap[ií]tulo|chapter|parte|part)\s+\d+$", text.strip()):
        return False
    return bool(re.search(r"\d[\d.,/]*\s*[^\W\d_]{0,6}\.?$", text))


def splice_into_items(run_text, page_pdf, items, context):
    """Puts ``run_text`` (PDF lines hidden under a figure) back in the Docling
    item that lost them. ``before``/``after``: the ``context`` compact
    characters of PDF text right before/after the run.

    - gap: before+after glued together in exactly one item (Tormenta 20 PDF 28,
      "Depois, por conta ⟂ de um estratagema… ⟂ nado foram");
    - end of a paragraph: exactly one item ends with ``before`` and has no final
      punctuation, and the run starts in lowercase (Numenera PDF 29, "Seja como
      for, ⟂ o lugar deles costuma ser no meio da briga.");
    - start of a paragraph: exactly one item starts with ``after`` in lowercase
      and the run has no final punctuation.
    Returns (before text, after text) for the report, or None."""
    rc = compact(run_text)
    i = page_pdf.find(rc)
    if not rc or i < 0 or page_pdf.find(rc, i + 1) >= 0:
        return None
    before = page_pdf[max(0, i - context):i]
    after = page_pdf[i + len(rc):i + len(rc) + context]
    middle = re.sub(r"\s+", " ", run_text).strip()
    middle = re.sub(r"(\w)- (\w)", lambda m: m.group(1) + m.group(2), middle)
    maps = [(item, *compact_map(item.text)) for item in items]

    def put(item, pos):
        left, right = item.text[:pos].rstrip(), item.text[pos:].lstrip()
        if middle.endswith("-") and right[:1].isalpha():
            item.text = f"{left} {middle[:-1]}{right}".strip()          # "pelo Rei-" + "nado"
        else:
            item.text = f"{left} {middle} {right}".strip()
        return left[-30:], right[:30]

    if len(before) == context and len(after) == context:
        hits = [(item, index[j + len(before) - 1] + 1) for item, ic, index in maps
                for j in [ic.find(before + after)] if j >= 0 and ic.find(before + after, j + 1) < 0]
        if len(hits) == 1:
            return put(*hits[0])
    if len(before) == context and middle[:1].islower():
        hits = [item for item, ic, _ in maps
                if ic.endswith(before) and not re.search(r"[.!?:…\"”)]$", item.text.strip())]
        if len(hits) == 1:
            return put(hits[0], len(hits[0].text))
    if len(after) == context and not re.search(r"[.!?:…\"”)]$", middle):
        hits = [item for item, ic, _ in maps if ic.startswith(after) and item.text.strip()[:1].islower()]
        if len(hits) == 1:
            return put(hits[0], 0)
    return None


@register
class DetectTitleBanners(Step):
    name = "detect_title_banners"
    phase = "process"
    engines = {"docling"}
    description = ("Títulos desenhados sobre imagem viram texto; texto real coberto por figura volta ao "
                   "parágrafo ou é recuperado abaixo da imagem.")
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
        "duplicate_tolerance": 1.0,  # same text drawn twice within 1 pt = read once
        "splice_context": 20,       # compact chars of PDF text around a hidden run
        "min_exported_match": 15,   # shorter lines: exported only inside an item box or next to a long line
        "exported_box_margin": 3,
        "refuse_trailing_number": True,  # "Montante 5 shins", "Criação, p.117": not titles
    }
    uses = {"bookmarks", "repeated_lines"}

    def run(self, ctx, doc):
        st, p, rep = ctx.intermediate, self.p, ctx.report
        reader = ctx.reader if ctx.pdf_path else None
        bookmarks = ctx.data["bookmarks"] or []
        repeated_keys = [r[1] for r in ctx.data["repeated_lines"] or []]
        exported, page_items, exported_titles = {}, {}, {}   # texts Docling already exported, per page (do not duplicate)
        for item, _ in st.doc.iterate_items():
            if getattr(item, "text", None) and item.prov:
                exported.setdefault(item.prov[0].page_no, set()).add(compact(item.text))
                page_items.setdefault(item.prov[0].page_no, []).append(item)
                if getattr(item, "label", None) in ("section_header", "title"):   # str enum
                    exported_titles.setdefault(item.prov[0].page_no, set()).add(compact(item.text))
            elif getattr(getattr(item, "data", None), "grid", None) and item.prov:
                # table: each row counts as exported text ("Montante 5 shins", Numenera PDF 97)
                for row in item.data.grid:
                    exported.setdefault(item.prov[0].page_no, set()).add(
                        compact(" ".join(cell.text for cell in row if getattr(cell, "text", ""))))
        candidates, banners, recovered, hidden, strong = {}, {}, {}, {}, {}
        figures = st.figures
        pdf_text = {}

        def page_pdf(page):
            if page not in pdf_text:
                try:
                    pdf_text[page] = compact(reader.pages[page - 1].extract_text() or "")
                except Exception:
                    pdf_text[page] = ""
            return pdf_text[page]

        def bookmark_for(text, page):
            return next((b for b in bookmarks if b.pdf_page in (page, (page or 0) + 1)
                         and similar(text, b.title)), None)

        def level_for(b, picture):
            return b.level if b else (1 if st.relative_area(picture) >= p.chapter_area else 2)

        def found(c, page):
            return bool(c) and any(c in e for e in exported.get(page, ()))

        def is_exported(lines, n, page):
            """Line n of the figure is already in the Docling text. A short line
            ("os escolhidos") can be found inside any paragraph, so it also needs
            (a) to lie inside the box of a Docling item that has it, or (b) to be
            found glued to a LONG neighbour line that is exported too (Docling
            boxes can be smaller than the paragraph). Tormenta 20 PDF 25: the
            caption "Humanos são / os escolhidos / dos deuses" repeats words of the
            paragraph, but its lines are short and outside any item box."""
            c = compact(lines[n]["text"])
            if not found(c, page):
                return False
            if len(c) >= p.min_exported_match or c in exported.get(page, ()):
                return True   # long, or a whole item / table row ("Montante 5 shins")
            x, y = lines[n]["x"], -lines[n]["y_neg"]
            if any(c in e and inside(x, y, box, margin=p.exported_box_margin) for box, e in item_boxes(page)):
                return True
            for m in (n - 1, n + 1):
                if 0 <= m < len(lines) and lines[m]["col"] == lines[n]["col"]:
                    other = compact(lines[m]["text"])
                    if len(other) >= p.min_exported_match and found(other, page) and found(
                            other + c if m < n else c + other, page):
                        return True
            return False

        boxes_cache = {}

        def item_boxes(page):
            if page not in boxes_cache:
                boxes_cache[page] = []
                for item in page_items.get(page, []):
                    try:
                        bb = st.bbox_bottom_left(item)
                    except Exception:
                        continue
                    boxes_cache[page].append(((bb.l, bb.b, bb.r, bb.t), compact(item.text)))
            return boxes_cache[page]

        for k, (picture, img, _h) in enumerate(figures):
            if img is None or min(img.size) < p.min_side_px:
                continue
            # 1st: REAL PDF text inside the figure, without running headers/watermarks
            lines = figure_lines(reader, picture, st, p.duplicate_tolerance) if reader else []
            lines = [l for l in lines if re.search(r"[^\W\d_]", l["text"])
                     and not _is_repeated(l["text"], repeated_keys)]
            real = [l["text"] for l in lines]
            letters = sum(c.isalpha() for l in real for c in l)
            if lines:
                # real text: lines Docling did not export come from the PDF, never from
                # the image (Tormenta 20 PDF 28, Elfo); with min_real_letters or more
                # the figure never goes to OCR/model for transcription
                page = picture.prov[0].page_no
                hidden[k] = [(n, l) for n, l in enumerate(lines) if not is_exported(lines, n, page)]
                strong[k] = letters >= p.min_real_letters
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
                b = next((b for b in bookmarks if b.pdf_page in (page, page + 1)
                          and similar(text, b.title)), None)
                if (len(text) <= p.max_title_chars and len(real) <= p.max_title_lines
                        and sum(c.isalpha() for c in text) >= 3
                        and not text[0].islower() and not re.search(r"[.,;:!?\"”]$", text)
                        and compact(text) not in exported.get(page, set())
                        # the figure box got only the 1st line of an exported title
                        # (Livro de Regras PDF 19: "ARQUÉTIPOS DO" of "…DO VELHO OESTE");
                        # only titles: "Armas" is not half of "Armas Simples. Armas de…"
                        # (Tormenta 20 PDF 148)
                        and not any(e.startswith(compact(text)) and len(e) <= 2 * p.max_title_chars
                                    for e in exported_titles.get(page, ()))
                        # table row or page reference over an illustration (Numenera PDF 97, 275)
                        and not (not b and (is_fake_heading(text)
                                            or (p.refuse_trailing_number and ends_in_number(text))))):
                    level = level_for(b, picture)
                    banners[k] = (level, text)
                    hidden.pop(k, None)   # it was only the title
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
        for k, missing in hidden.items():
            page = figures[k][0].prov[0].page_no
            # runs of consecutive hidden lines (same column): put back in the paragraph if possible
            runs, left = [], []
            for n, l in missing:   # n: position among all the lines of the figure
                if runs and runs[-1][-1][0] == n - 1 and runs[-1][-1][1]["col"] == l["col"]:
                    runs[-1].append((n, l))
                else:
                    runs.append([(n, l)])
            spliced = 0
            for run in ([l for _, l in r] for r in runs):
                text = " ".join(l["text"] for l in run)
                done = splice_into_items(text, page_pdf(page), page_items.get(page, []),
                                         p.splice_context) if reader else None
                if done:
                    before, after = done
                    spliced += 1
                    rep.review(f"Pág. PDF {page}: texto do PDF coberto por figura, reinserido no parágrafo: "
                               f"'…{before} ⟂ {text[:60]} ⟂ {after}…'")
                else:
                    left.extend(run)
            if not strong[k] and not spliced and not left:
                continue   # little real text, all exported: the image reader decides
            # the figure is art: never transcribed (its text came from the PDF; a short
            # one too: margin reference "Criação, p.117" over an icon, Numenera PDF 275)
            if left and not strong[k]:   # plain text: the title rules above already said no
                recovered[k] = re.sub(r"\s+", " ", " ".join(l["text"] for l in left)).strip()
            else:
                recovered[k] = format_real_text(left, repeated_keys) if left else ""
            if recovered[k]:
                rep.review(f"Pág. PDF {page}: texto do PDF engolido por figura, "
                           f"recuperado (confira parágrafos): '{recovered[k][:60]}...'")
        st.banners, st.recovered_text = banners, recovered

