"""``pdf2md profile BOOK.pdf``: quick survey of a PDF (seconds, pypdf only) to
choose the conversion parameters: bookmarks, offset, fonts, images, repeated
text, and a suggested command. Port of v2 ``perfil`` (PDF2MD.md §5.11)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from .pdf.bookmarks import read_bookmarks
from .pdf.drawing import font_family
from .pdf.offset import estimate_offset
from .pdf.text import sample_pages
from .steps.post.remove_repeated_lines import mask
from .steps.pre.detect_repeated_lines import DetectRepeatedLines


def profile(pdf_path: Path) -> str:
    from pypdf import PdfReader
    reader = PdfReader(str(pdf_path))
    n = len(reader.pages)
    out = [f"Perfil de: {pdf_path.name}",
           f"Páginas: {n}   Tamanho: {pdf_path.stat().st_size / 1e6:.1f} MB", ""]

    bookmarks = read_bookmarks(reader)
    if bookmarks:
        levels = Counter(b.level for b in bookmarks)
        out.append(f"Marcadores: {len(bookmarks)} (por nível: "
                   + ", ".join(f"{'#' * k}={v}" for k, v in sorted(levels.items()))
                   + f"); entre colchetes (quadros): {sum(b.side for b in bookmarks)}")
        out.append("  Amostra da árvore:")
        seen = Counter()
        for b in bookmarks:
            if seen[b.level] < (6 if b.level <= 2 else 3):
                seen[b.level] += 1
                out.append(f"    {'  ' * (b.level - 1)}{'#' * b.level} {b.title[:60]}  (PDF {b.pdf_page})")
    else:
        out.append("Marcadores: nenhum (níveis de título virão do tamanho da fonte)")
    out.append("")

    est = estimate_offset(reader)
    if est:
        stable = "estável" if not est["divergent"] else f"{len(est['divergent'])} página(s) divergente(s)"
        out.append(f"Offset estimado: {est['offset']} ({est['votes']} de {est['samples']} páginas com "
                   f"número; {stable})")
        for pg, c in est["divergent"][:8]:
            out.append(f"    PDF {pg}: números indicam offset {c}")
    else:
        out.append("Offset estimado: não encontrado (sem números de página no texto); informe à mão")
        est = {"offset": 0}
    out.append("")

    # fonts (sample): body = size/family with the most characters
    by_size, by_family, short = Counter(), Counter(), Counter()
    sample = sample_pages(n, 30)
    for pg in sample:
        spans = []

        def visitor(text, cm, tm, font_dict, font_size):
            t = (text or "").strip()
            if not t or not font_size:
                return
            scale = (tm[2] ** 2 + tm[3] ** 2) ** 0.5 * ((cm[2] ** 2 + cm[3] ** 2) ** 0.5 or 1)
            spans.append((t, round(font_size * (scale or 1), 1),
                          font_family((font_dict or {}).get("/BaseFont", "?"))))

        try:
            reader.pages[pg - 1].extract_text(visitor_text=visitor)
        except Exception:
            continue
        for t, size, fam in spans:
            by_size[size] += len(t)
            by_family[fam] += len(t)
            if len(t) <= 60:
                short[(size, fam)] += 1
    if by_size:
        body = by_size.most_common(1)[0][0]
        out.append(f"Fonte do corpo: {body} pt, família '{by_family.most_common(1)[0][0]}'")
        out.append("Famílias (por caracteres): " + ", ".join(f"{f} {k}" for f, k in by_family.most_common(6)))
        cand = sorted(((size, fam, k) for (size, fam), k in short.items() if size > body * 1.15 and k >= 3),
                      reverse=True)[:8]
        if cand:
            out.append("Tamanhos maiores que o corpo (candidatos a título; trechos curtos na amostra):")
            for size, fam, k in cand:
                out.append(f"    {size} pt  {fam}  ({k}x)")
    out.append("")

    # images and pages without text (sample)
    no_text, full_bg, n_imgs = [], [], 0
    for pg in sample:
        page = reader.pages[pg - 1]
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        if len(text.strip()) < 40:
            no_text.append(pg)
        pw, ph = float(page.mediabox.width), float(page.mediabox.height)
        areas = []

        def before(op, args, cm, tm):
            if op == b"Do" and args and str(args[0]).startswith("/Im"):
                areas.append(abs(cm[0] * cm[3] - cm[1] * cm[2]))

        try:
            page.extract_text(visitor_operand_before=before)
        except Exception:
            pass
        n_imgs += len(areas)
        if any(a >= 0.9 * pw * ph for a in areas):
            full_bg.append(pg)
    out.append(f"Imagens (amostra de {len(sample)} páginas): {n_imgs} desenhadas "
               f"(~{n_imgs / max(1, len(sample)):.1f} por página); fundo de página inteira em "
               f"{len(full_bg)}; páginas quase sem texto: {len(no_text)}"
               + (f" (PDF {', '.join(map(str, no_text[:10]))})" if no_text else ""))
    out.append("")

    repeated = DetectRepeatedLines().detect(reader)
    if repeated:
        out.append("Textos repetidos em muitas páginas (serão removidos na conversão):")
        for text, _, fraction, kind in repeated[:10]:
            shown = f"oculto, {len(text)} caracteres" if kind == "watermark" else mask(text)[:60]
            out.append(f"    {fraction:.0%}  {'marca d’água' if kind == 'watermark' else 'cabeçalho corrido'}: "
                       f"'{shown}'")
    else:
        out.append("Textos repetidos em muitas páginas: nenhum")
    out.append("")

    note = "" if bookmarks else "  (sem marcadores: confira os níveis; ajuste measure_fonts.threshold se preciso)"
    out.append("Comando sugerido:")
    out.append(f'    python -m pdf2md convert "{pdf_path.name}" -o PASTA_SAIDA --offset {est["offset"]}{note}')
    tests = []
    middle = n // 2
    for start in (max(1, n // 10), max(1, middle - 3)):
        tests.append(f"--pages {start}-{min(n, start + 7)}")
    if bookmarks and any(b.side for b in bookmarks):
        pg = next(b.pdf_page for b in bookmarks if b.side)
        tests.append(f"--pages {max(1, pg - 1)}-{min(n, pg + 2)}  (tem quadro)")
    out.append("Trechos para teste rápido: " + "; ".join(tests))
    return "\n".join(out)
