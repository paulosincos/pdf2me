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


def positioned_pieces(page) -> list[tuple]:
    """[(text, x, y, font name, effective size)] of the page text, in drawing order."""
    out = []

    def visitor(text, cm, tm, font_dict, font_size):
        if not (text or "").strip() or not font_size:
            return
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        scale = (tm[2] ** 2 + tm[3] ** 2) ** 0.5 * ((cm[2] ** 2 + cm[3] ** 2) ** 0.5 or 1)
        out.append((text, x, y, str((font_dict or {}).get("/BaseFont", "?")),
                    round(font_size * (scale or 1), 1)))

    try:
        page.extract_text(visitor_text=visitor)
    except Exception:
        return []
    return out


def find_piece(pieces: list[tuple], snippet: str, at_end: bool):
    """The piece holding the (compact) snippet's last or first character, if the
    snippet appears exactly once on the page; else None."""
    joined, owner = [], []
    for k, p in enumerate(pieces):
        c = compact(p[0])
        joined.append(c)
        owner.extend([k] * len(c))
    text = "".join(joined)
    i = text.find(snippet)
    if i < 0 or len(snippet) < 8 or text.find(snippet, i + 1) >= 0:
        return None
    return pieces[owner[i + len(snippet) - 1] if at_end else owner[i]]


def column_edge(pieces: list[tuple], piece: tuple, page_width: float, bottom: bool,
                tolerance: float) -> bool:
    """Is ``piece`` the lowest (bottom) / highest (top) line of its column, among
    the pieces with the same font size? Two columns: left / right half of the page."""
    def half(p):
        return 0 if p[1] < page_width / 2 else 1
    same = [p for p in pieces if abs(p[4] - piece[4]) < 0.3 and half(p) == half(piece)]
    if bottom:
        return not any(p[2] < piece[2] - tolerance for p in same)
    return not any(p[2] > piece[2] + tolerance for p in same)


def continues_by_position(reader, page_a: int, page_b: int, end_a: str, start_b: str,
                          snippet: int, tolerance: float) -> tuple[bool, str]:
    """Second PDF check for joins (README.md, "Step rules"): A ends at the foot of a column
    and B starts at the top of the NEXT column (same page, left -> right) or of the
    next page, in the same font and size. Returns (ok, reason)."""
    a_snip, b_snip = compact(end_a)[-snippet:], compact(start_b)[:snippet]
    for pa in (page_a, page_a - 1, page_a + 1):
        for pb in (pa, pa + 1):
            if not (1 <= pa <= len(reader.pages) and 1 <= pb <= len(reader.pages)):
                continue
            pieces_a = positioned_pieces(reader.pages[pa - 1])
            pieces_b = pieces_a if pb == pa else positioned_pieces(reader.pages[pb - 1])
            a = find_piece(pieces_a, a_snip, at_end=True)
            b = find_piece(pieces_b, b_snip, at_end=False)
            if not a or not b:
                continue
            width = float(reader.pages[pa - 1].mediabox.width)
            if a[3] != b[3] or abs(a[4] - b[4]) >= 0.3:
                return False, "different font"
            if not column_edge(pieces_a, a, width, bottom=True, tolerance=tolerance):
                return False, "A does not end at the foot of the column"
            if not column_edge(pieces_b, b, width, bottom=False, tolerance=tolerance):
                return False, "B does not start at the top of the column"
            def has_half(pieces, size, right):
                return any(abs(p[4] - size) < 0.3 and (p[1] >= width / 2) == right for p in pieces)
            if pb == pa and not (a[1] < width / 2 <= b[1]):
                return False, "not the next column"
            if pb == pa + 1:
                a_last = a[1] >= width / 2 or not has_half(pieces_a, a[4], right=True)
                b_first = b[1] < width / 2 or not has_half(pieces_b, b[4], right=False)
                if not (a_last and b_first):
                    return False, "not the next column"
            return True, f"foot of the column (PDF {pa}) → top of the next (PDF {pb})"
    return False, "span not found (or repeated) in the PDF"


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
