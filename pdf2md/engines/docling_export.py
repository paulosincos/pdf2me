"""DoclingDocument -> Markdown with page markers (contract in engines/base.py).

1. place the embedded images Docling did not detect (collect_images keeps
   them; ``recover_missing_images``): each goes after the nearest text item
   above it in the same column, moving down past paragraphs that continue
   (so the paragraph joining is not blocked); none found: end of the page,
   with ``[REVIEW]``. A temporary token in the anchor item's text marks the
   place during the export;
2. export the WHOLE document at once (tables/paragraphs are not cut at page
   breaks) and put each transcription in place of its placeholder image;
3. map the blocks to pages (pages without any item get an empty block);
4. rescue almost empty pages through the image reader (``rescue_empty_pages``);
5. write the image manifest.
"""

from __future__ import annotations

import re
import urllib.parse

from ..document import PAGE_MARKER, Document
from ..vision.reader import DRAWING

PAGE_BREAK = "<!-- page-break -->"
TOKEN = "PDFMDIMG{:05d}Z"
RE_TOKEN = re.compile(r"[ \t]*PDFMDIMG(\d{5})Z")
ANCHOR_LABELS = {"text", "paragraph", "section_header", "list_item", "caption", "footnote", "title",
                 "code", "formula", "reference"}
RE_OPEN_END = re.compile(r"[\w,;\-–—]\s*$")      # ends without final punctuation: continues


def export_markdown(ctx, p) -> Document:
    from docling_core.types.doc import ImageRefMode
    st = ctx.intermediate
    doc, reader = st.doc, ctx.image_reader
    files = getattr(st, "image_files", None)
    placed, tails, heads = {}, {}, {}
    if files is not None and p["recover_missing_images"]:
        placed, tails, heads = _place_missing_images(ctx, st, reader)

    def finish(md: str) -> str:
        for key, text in st.transcriptions.items():
            md = re.sub(r"!\[[^\]]*\]\(" + re.escape(key) + r"\)", lambda _m, t=text: t, md)
        md = RE_TOKEN.sub(lambda m: "\n\n" + placed[int(m.group(1))][2] + "\n\n"
                          if int(m.group(1)) in placed else "", md)
        return re.sub(r"\n*<!-- image -->\n*", "\n\n", md)   # ignored ornaments: no empty marker

    originals = {}
    for n, (item, page, _content) in placed.items():
        originals.setdefault(id(item), (item, item.text))
        item.text = f"{item.text} {TOKEN.format(n)}"
    try:
        raw = doc.export_to_markdown(image_mode=ImageRefMode.REFERENCED,
                                     page_break_placeholder=PAGE_BREAK, include_annotations=False)
        md = finish(raw)
        blocks = md.split(PAGE_BREAK)
        numbers = sorted(doc.pages.keys())
        with_content = sorted({prov.page_no for item, _ in doc.iterate_items() for prov in (item.prov or [])})
        if len(blocks) == len(with_content):
            by_page = dict(zip(with_content, blocks))
            blocks = [by_page.get(n, "") for n in numbers]
        elif len(blocks) != len(numbers):
            if p.get("per_page_on_mismatch", True):
                print(f"Warning: {len(blocks)} blocks for {len(numbers)} pages; exporting page "
                      "by page to keep the numbering.")
                raw = ""
                blocks = []
                for n in numbers:
                    part = doc.export_to_markdown(image_mode=ImageRefMode.REFERENCED, page_no=n,
                                                  include_annotations=False)
                    raw += part
                    blocks.append(finish(part))
            else:
                print(f"Warning: {len(blocks)} blocks for {len(numbers)} pages; numbering may be shifted.")
    finally:
        for item, text in originals.values():
            item.text = text
    exported = {int(m) for m in re.findall(r"PDFMDIMG(\d{5})Z", raw)}
    for n, (item, page, content) in placed.items():
        if n not in exported:                       # anchor not exported: end of the page
            tails.setdefault(page, []).append(content)
            ctx.report.review(f"PDF p. {page}: image placed at the end of the page "
                              "(its anchor text was not exported)")

    parts = []
    for page_no, block in zip(numbers, blocks):
        book_page = page_no - ctx.offset
        block = block.strip()
        if heads.get(page_no):
            block = "\n\n".join(heads[page_no] + ([block] if block else []))
        for content in tails.get(page_no, []):
            block += f"\n\n{content}"
        clean = block.replace("<!-- image -->", "").strip()
        page = doc.pages[page_no]
        if (p["rescue_empty_pages"] and len(clean) < p["rescue_min_chars"] and "![" not in block
                and page.image and page.image.pil_image):
            print(f"Rescuing page {page_no} (book p. {book_page})...")
            answer = reader.read(page.image.pil_image, st.stats, page_no)
            prefix = f"{clean}\n\n" if clean else ""
            if answer.strip().upper() == DRAWING:
                if files is not None:
                    file = files.page_image(page.image.pil_image, page_no)
                    uri = urllib.parse.quote(files.uri(file))
                else:
                    name = f"page_{page_no:03d}.png"
                    st.image_dir.mkdir(parents=True, exist_ok=True)
                    page.image.pil_image.save(st.image_dir / name, format="PNG")
                    uri = urllib.parse.quote(f"{st.image_dir.name}/{name}")
                block = f"{prefix}![Página {book_page}]({uri})"
            else:
                block = f"{prefix}{answer}"
        if book_page > 0:
            parts.append(PAGE_MARKER.format(book_page))
        if block:
            parts.append(block)
    if files is not None:
        _report_images(ctx, st)
        manifest = files.write_manifest()
        if files.entries:
            linked = sum(1 for e in files.entries.values() if e.get("linked"))
            print(f"{len(files.entries)} image files ({linked} linked) saved to: {st.image_dir}")
            print("Image files: " + ", ".join(f"{k}: {v}" for k, v in sorted(files.rules.items())))
        if manifest:
            print(f"Image manifest: {manifest.name}")
    return Document("\n\n".join(parts), ctx.offset)


# -- images Docling missed ---------------------------------------------------------

def _box_of(st, item):
    try:
        bb = st.bbox_bottom_left(item)
        return (min(bb.l, bb.r), min(bb.b, bb.t), max(bb.l, bb.r), max(bb.b, bb.t))
    except Exception:
        return None


def _inside_kept(st):
    """{page: [boxes]} of the Docling figures kept in the output (drawings,
    transcriptions, headings)."""
    kept = {}
    for picture in st.doc.pictures:
        if picture.image is None:
            continue
        box = _box_of(st, picture)
        if box:
            kept.setdefault(picture.prov[0].page_no, []).append(box)
    return kept


def _anchors(st):
    """{page: [(order, item, box)]} of the text items, in reading order."""
    out = {}
    for order, (item, _level) in enumerate(st.doc.iterate_items()):
        label = str(getattr(item, "label", "")).lower().split(".")[-1]
        if label not in ANCHOR_LABELS or not getattr(item, "prov", None) or not hasattr(item, "text"):
            continue
        box = _box_of(st, item)
        if box:
            out.setdefault(item.prov[0].page_no, []).append((order, item, box))
    return out


def anchor_for(items, box, min_overlap: float = 0.3):
    """Item after which an image goes: the nearest one above it in the same
    column; at the top of a column, the item before the first one below it.
    Paragraphs that continue (no final punctuation) are passed. Returns
    (item or None, how): how = "above" | "column top" | "page top" | "".
    """
    if not items:
        return None, ""
    x0, y0, x1, y1 = box
    cy = (y0 + y1) / 2

    def same_column(b):
        overlap = min(b[2], x1) - max(b[0], x0)
        return overlap > min_overlap * min(b[2] - b[0], x1 - x0)

    column = [t for t in items if same_column(t[2])]
    above = [t for t in column if (t[2][1] + t[2][3]) / 2 > cy]
    below = [t for t in column if (t[2][1] + t[2][3]) / 2 <= cy]
    if above:
        k = items.index(min(above, key=lambda t: abs(t[2][1] - y1)))
        how = "above"
    elif below:
        k = items.index(min(below, key=lambda t: t[0])) - 1
        how = "column top"
        if k < 0:
            return None, "page top"
    else:
        return None, ""
    while k + 1 < len(items) and RE_OPEN_END.search(items[k][1].text or ""):
        k += 1
    return items[k][1], how


def _place_missing_images(ctx, st, reader):
    """({token number: (anchor item, page, Markdown)}, {page: [Markdown at the end]},
    {page: [Markdown at the start]})."""
    images, files = st.images, st.image_files
    used = getattr(st, "images_used", set())
    kept = _inside_kept(st)
    anchors = _anchors(st)
    place = getattr(files, "place_in_text", True)
    placed, tails, heads, n = {}, {}, {}, 0
    pages = sorted(st.doc.pages.keys())
    for page in pages:
        size = images.inv.page_size.get(page)
        if not size:
            continue
        top = []
        for iid, use in images.uses_on(page):
            if not images.wanted(iid) or (iid, page) in used:
                continue
            box = (max(0, use.box[0]), max(0, use.box[1]), min(size[0], use.box[2]), min(size[1], use.box[3]))
            if box[2] <= box[0] or box[3] <= box[1]:
                continue
            cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            if any(b[0] - 2 <= cx <= b[2] + 2 and b[1] - 2 <= cy <= b[3] + 2 for b in kept.get(page, [])):
                continue                              # inside a figure already in the output
            used.add((iid, page))
            decision, reason, _ = images.decision(iid)
            try:
                answer = reader.read(images.inv.pixels(iid).convert("RGB"), st.stats, page)
            except Exception:                         # noqa: BLE001
                answer = ""
            name = images.names[iid]
            if reader.valid(answer):
                content = answer
                st.stats["recovered images transcribed"] = st.stats.get("recovered images transcribed", 0) + 1
            else:
                if reason == "labels":
                    files.original(iid, linked=False)
                    file = files.render("labels", page, box, iid)
                elif reason == "spread":
                    files.original(iid, linked=False)
                    file = files.render("page", page, box, iid)
                else:
                    file = files.original(iid)
                content = f"![Ilustração recuperada do PDF]({urllib.parse.quote(files.uri(file))})"
                st.stats["recovered from the PDF"] = st.stats.get("recovered from the PDF", 0) + 1
            if decision == "doubt":
                ctx.report.review(f"PDF p. {page}: image {name} kept in doubt ({reason})")
            item, how = anchor_for(anchors.get(page, []), box) if place else (None, "")
            if item is not None:
                n += 1
                placed[n] = (item, page, content)
            elif how == "page top":
                top.append(content)
            else:
                tails.setdefault(page, []).append(content)
                if place and anchors.get(page):       # a page with no text has no other place
                    ctx.report.review(f"PDF p. {page}: image {name} placed at the end of the page "
                                      "(no text next to it to anchor it)")
        if top:
            heads.setdefault(page, []).extend(top)
    st.images_used = used
    recovered = st.stats.get("recovered from the PDF", 0)
    if recovered:
        print(f"Images missed by Docling, recovered from the PDF: {recovered}")
    return placed, tails, heads


def _report_images(ctx, st):
    """Per page: images kept, in doubt and discarded (with the reason)."""
    images, rep = st.images, ctx.report
    pages = set(st.doc.pages.keys())
    counts = {}
    for iid, name in sorted(images.names.items(), key=lambda kv: kv[1]):
        image = images.inv.images[iid]
        if image.first.page not in pages:
            continue
        decision, reason, source = images.decision(iid)
        counts[(decision, reason)] = counts.get((decision, reason), 0) + 1
        if decision == "discard" and reason not in ("small", "repeated"):
            rep.add(f"PDF p. {image.first.page}: image {name} discarded ({reason}"
                    f"{', by the user' if source == 'user' else ''})")
    if counts:
        rep.add("Embedded images: " + ", ".join(f"{d} ({r}): {n}" for (d, r), n in sorted(counts.items())))
