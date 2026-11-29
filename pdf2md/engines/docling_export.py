"""DoclingDocument -> Markdown with page markers (contract in engines/base.py).

1. export the WHOLE document at once (tables/paragraphs are not cut at page
   breaks) and put each transcription in place of its placeholder image;
2. map the blocks to pages (pages without any item get an empty block);
3. per page, in order: append embedded images Docling did not detect
   (``recover_missing_images``) and rescue almost empty pages through the
   image reader (``rescue_empty_pages``). Kept together because the image
   numbering (ilustracao_NNN) follows that order.
"""

from __future__ import annotations

import re
import urllib.parse

from ..document import PAGE_MARKER, Document
from ..vision.images import to_png
from ..vision.reader import DRAWING

PAGE_BREAK = "<!-- quebra-de-pagina -->"


def export_markdown(ctx, p) -> Document:
    from docling_core.types.doc import ImageRefMode
    st = ctx.intermediate
    doc, image_dir, reader = st.doc, st.image_dir, ctx.image_reader
    def finish(md: str) -> str:
        for key, text in st.transcriptions.items():
            md = re.sub(r"!\[[^\]]*\]\(" + re.escape(key) + r"\)", lambda _m, t=text: t, md)
        return re.sub(r"\n*<!-- image -->\n*", "\n\n", md)   # ignored ornaments: no empty marker

    md = finish(doc.export_to_markdown(image_mode=ImageRefMode.REFERENCED,
                                       page_break_placeholder=PAGE_BREAK, include_annotations=False))
    blocks = md.split(PAGE_BREAK)
    numbers = sorted(doc.pages.keys())
    with_content = sorted({prov.page_no for item, _ in doc.iterate_items() for prov in (item.prov or [])})
    if len(blocks) == len(with_content):
        by_page = dict(zip(with_content, blocks))
        blocks = [by_page.get(n, "") for n in numbers]
    elif len(blocks) != len(numbers):
        if p.get("per_page_on_mismatch", True):
            print(f"Aviso: {len(blocks)} blocos para {len(numbers)} páginas; exportando página "
                  "por página para manter a numeração.")
            blocks = [finish(doc.export_to_markdown(image_mode=ImageRefMode.REFERENCED, page_no=n,
                                                    include_annotations=False)) for n in numbers]
        else:
            print(f"Aviso: {len(blocks)} blocos para {len(numbers)} páginas; numeração pode ficar deslocada.")

    extras = _missing_images(st) if p["recover_missing_images"] else {}
    n_extras = sum(len(v) for v in extras.values())
    if n_extras:
        print(f"Imagens não detectadas pelo Docling, recuperadas do PDF: {n_extras}")

    def save(img, name):
        image_dir.mkdir(parents=True, exist_ok=True)
        to_png(img).save(image_dir / name, format="PNG")

    parts = []
    for page_no, block in zip(numbers, blocks):
        book_page = page_no - ctx.offset
        block = block.strip()
        for img in extras.get(page_no, []):
            try:
                answer = reader.read(img.convert("RGB"), st.stats, page_no)
            except Exception:
                answer = ""
            if reader.valid(answer):
                block += f"\n\n{answer}"
            else:
                st.counter += 1
                name = f"ilustracao_{st.counter:03d}.png"
                save(img, name)
                block += f"\n\n![Ilustração recuperada do PDF]({urllib.parse.quote(f'{image_dir.name}/{name}')})"
        clean = block.replace("<!-- image -->", "").strip()
        page = doc.pages[page_no]
        if (p["rescue_empty_pages"] and len(clean) < p["rescue_min_chars"] and "![" not in block
                and page.image and page.image.pil_image):
            print(f"Resgatando página {page_no} (livro p. {book_page})...")
            answer = reader.read(page.image.pil_image, st.stats, page_no)
            prefix = f"{clean}\n\n" if clean else ""
            if answer.strip().upper() == DRAWING:
                st.counter += 1
                name = f"pagina_{page_no:03d}.png"
                image_dir.mkdir(parents=True, exist_ok=True)
                page.image.pil_image.save(image_dir / name, format="PNG")
                block = f"{prefix}![Página {book_page}]({image_dir.name}/{name})"
            else:
                block = f"{prefix}{answer}"
        if book_page > 0:
            parts.append(PAGE_MARKER.format(book_page))
        if block:
            parts.append(block)
    if st.counter:
        print(f"{st.counter} ilustrações salvas em: {image_dir}")
    return Document("\n\n".join(parts), ctx.offset)


def _missing_images(st) -> dict:
    """Embedded images not used to replace a Docling crop and not inside a kept
    Docling figure: {pdf page: [PIL images]}."""
    kept = {}
    for picture in st.doc.pictures:
        if picture.image is None:
            continue
        try:
            bb = st.bbox_bottom_left(picture)
            kept.setdefault(picture.prov[0].page_no, []).append((bb.l, bb.b, bb.r, bb.t))
        except Exception:
            pass

    def inside_kept(page, box):
        if not box:
            return False
        cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        return any(l - 2 <= cx <= r + 2 and b - 2 <= cy <= t + 2 for l, b, r, t in kept.get(page, []))

    extras = {pg: [e["img"] for e in items if not e["used"] and not inside_kept(pg, e["box"])]
              for pg, items in st.embedded.items()}
    return {pg: v for pg, v in extras.items() if v}
