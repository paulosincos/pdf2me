"""Plain text and positioned lines of the PDF (pypdf)."""

from __future__ import annotations

import re

from ..text import compact


def sample_pages(n: int, count: int = 37) -> list[int]:
    """Pages spread over the PDF (5% to 95%), skipping the first ones (cover, credits)."""
    return sorted({max(1, min(n, round(n * f / 40))) for f in range(2, 2 + count)} - {0})


def page_texts(reader) -> list[str]:
    """Plain text of each PDF page (pypdf ``extract_text``; "" on error)."""
    out = []
    for page in reader.pages:
        try:
            out.append(page.extract_text() or "")
        except Exception:
            out.append("")
    return out


def compact_pdf_text(reader, texts: list[str] | None = None) -> str:
    """Whole PDF text, compact (see text.compact), pages concatenated."""
    return "".join(compact(t) for t in (page_texts(reader) if texts is None else texts))


def lines_with_position(page):
    """[(text, relative y 0=bottom..1=top)]: pypdf pieces grouped by baseline."""
    pieces = []

    def visitor(text, cm, tm, font_dict, font_size):
        if (text or "").strip():
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            pieces.append((text, y))

    try:
        page.extract_text(visitor_text=visitor)
        height = float(page.mediabox.height) or 1
    except Exception:
        return []
    lines: dict[int, list[str]] = {}
    for text, y in pieces:
        for part in text.split("\n"):
            lines.setdefault(round(y), []).append(part)
    out = []
    for y, parts in lines.items():
        t = re.sub(r"\s+", " ", "".join(parts)).strip()
        if t:
            out.append((t, y / height))
    return out


def neighbors_in_pdf(pdf_text: str, end_a: str, start_b: str, snippet: int, max_distance: int) -> bool:
    """Is the end of A closely followed by the start of B in the PDF text? Avoids
    joining pieces the engine put out of order (e.g. SWADE "Pequenino", text
    around a figure). Snippet not found = not neighbors."""
    a = compact(end_a)[-snippet:]
    b = compact(start_b)[:snippet]
    if len(a) < 8 or len(b) < 4:
        return False
    pos = pdf_text.find(a)
    while pos >= 0:
        end = pos + len(a)
        if pdf_text.find(b, end, end + max_distance + len(b)) >= 0:
            return True
        pos = pdf_text.find(a, pos + 1)
    return False
