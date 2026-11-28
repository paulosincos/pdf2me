"""Font size of headings, read from the PDF. Port of v2 class ``Fontes``
(PDF2MD.md §5.3).

Two ways to turn a size into a heading level:

- calibration: headings matched to bookmarks vote size -> level;
- ranking: sizes of the headings the engine detected, largest first, become
  levels 2, 3, 4... (only frequent sizes; rare ones inherit the nearest).
"""

from __future__ import annotations

from ..document import RE_HEADING
from ..headings import is_fake_heading, is_label
from ..text import compact


class FontSizes:
    def __init__(self, reader, group_tolerance: float = 0.04, min_headings: int = 3):
        self.reader = reader
        self.group_tolerance = group_tolerance
        self.min_headings = min_headings
        self.cache: dict[int, list] = {}
        self.level_by_rank: dict[float, int] | None = None   # size -> level (ranking)
        self.calibration: dict[float, dict[int, int]] = {}   # size -> {level: votes}

    def spans(self, page: int):
        """[(compact text, effective size)] of a PDF page; consecutive pieces of the
        same size are joined ("REGRAS" + "SITUACIONAIS")."""
        if page in self.cache:
            return self.cache[page]
        raw = []

        def visitor(text, cm, tm, font_dict, font_size):
            t = (text or "").strip()
            if not t or not font_size:
                return
            scale = (tm[2] ** 2 + tm[3] ** 2) ** 0.5 * ((cm[2] ** 2 + cm[3] ** 2) ** 0.5 or 1)
            raw.append((t, round(font_size * (scale or 1), 1)))

        try:
            self.reader.pages[page - 1].extract_text(visitor_text=visitor)
        except Exception:
            pass
        joined = []
        for t, size in raw:
            if joined and joined[-1][1] == size:
                joined[-1][0] += " " + t
            else:
                joined.append([t, size])
        self.cache[page] = [(compact(t), size) for t, size in joined]
        return self.cache[page]

    def prepare_ranking(self, pages, threshold: float) -> None:
        """Ranking with the sizes of the detected headings only. '#' headings
        (chapters) are left out; the other sizes become levels 2, 3, 4..."""
        count: dict[float, int] = {}
        for page in pages:
            if page.pdf_page is None:
                continue
            for line in page.lines:
                m = RE_HEADING.match(line)
                if not m or len(m.group(1)) == 1 or is_fake_heading(m.group(2)) or is_label(m.group(2)):
                    continue
                size = self.size(page.pdf_page, m.group(2))
                if size:
                    count[size] = count.get(size, 0) + 1
        # group close sizes (difference < group_tolerance) and drop the rare ones
        groups = []
        for size in sorted(count, reverse=True):
            if groups and groups[-1][0] - size < groups[-1][0] * self.group_tolerance:
                groups[-1][1].append(size)
            else:
                groups.append([size, [size]])
        total = sum(count.values()) or 1
        valid = [g for g in groups
                 if sum(count[s] for s in g[1]) >= max(self.min_headings, total * threshold)]
        self.level_by_rank = {}
        for n, (_, members) in enumerate(valid):
            for s in members:
                self.level_by_rank[s] = min(6, n + 2)
        for g in groups:                       # rare: level of the nearest valid group
            for s in g[1]:
                if s not in self.level_by_rank and valid:
                    nearest = min(valid, key=lambda v: abs(v[0] - s))
                    self.level_by_rank[s] = self.level_by_rank[nearest[1][0]]

    def size(self, page: int, text: str):
        target = compact(text)
        if len(target) < 3:
            return None
        for p in (page, page - 1, page + 1):
            for c, size in self.spans(p):
                if c == target or (len(target) >= 6 and target in c and len(c) <= len(target) * 1.6):
                    return size
        return None

    def vote(self, size, level: int) -> None:
        if size is not None:
            votes = self.calibration.setdefault(size, {})
            votes[level] = votes.get(level, 0) + 1

    def level(self, size):
        if size is None:
            return None
        if size in self.calibration:                       # calibrated by bookmarks
            votes = self.calibration[size]
            return max(votes, key=votes.get)
        return (self.level_by_rank or {}).get(size)        # size ranking
