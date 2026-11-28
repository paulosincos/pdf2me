"""PDF bookmarks (outline) as a flat list. Port of v2 ``ler_marcadores``."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Bookmark:
    title: str
    level: int          # 1 = chapter (relative to the base depth)
    pdf_page: int
    side: bool          # "[Title]": sidebar/box convention (Deadlands Livro de Regras)
    used: bool = False  # matched to a heading of the Markdown


def read_bookmarks(reader, min_per_level: int = 3) -> list[Bookmark]:
    raw = []

    def walk(items, depth):
        for item in items:
            if isinstance(item, list):
                walk(item, depth + 1)
                continue
            try:
                page = reader.get_destination_page_number(item) + 1
            except Exception:
                continue
            title = (item.title or "").strip()
            if title:
                raw.append((depth, title, page))

    walk(reader.outline, 0)
    if not raw:
        return []
    # base level: the shallowest depth with at least `min_per_level` bookmarks
    # (skips nodes like "Capa" or the file name at the top of the tree)
    count: dict[int, int] = {}
    for depth, _, _ in raw:
        count[depth] = count.get(depth, 0) + 1
    base = min((d for d, n in count.items() if n >= min_per_level), default=0)
    out = []
    for depth, title, page in raw:
        if depth < base:
            continue
        side = title.startswith("[") and title.rstrip().endswith("]")
        out.append(Bookmark(title.strip().strip("[]").strip(), min(6, depth - base + 1), page, side))
    return out
