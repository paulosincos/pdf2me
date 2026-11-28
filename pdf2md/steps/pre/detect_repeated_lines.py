"""detect_repeated_lines - watermarks and running headers/footers.

Provides ``repeated_lines``: list of (original text, key, fraction of pages,
kind) with kind "watermark" or "header". Port of v2 ``detectar_repetidos``
(PDF2MD.md §5.10).

Measured: running headers in 43-58% of the pages; Tormenta 20 watermark 100%;
creature stat lines ("Atributos: Agilidade d6...") up to 22%; "Habilidades
Especiais:" 22%. A running header stays at the same height on every page (top,
bottom or rotated on the side); repeated at varying heights is content (e.g.
Numenera "REFERÊNCIA" side notes, 51% of the pages).
"""

from __future__ import annotations

import re
from collections import Counter

from ...pdf.text import lines_with_position, sample_pages
from ...step import Step, register


def repeated_key(line: str) -> str:
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", line.strip().lower()))


def can_be_repeated(key: str) -> bool:
    """Only text that is not ordinary rules content: no pure numbers, dice (d6),
    labels ('Habilidades Especiais:') or stats ('Aparar: 5')."""
    if len(key) < 4 or not re.search(r"[a-zà-ú]", key):
        return False
    return not re.search(r"\bd#|:\s*#|:$", key)


@register
class DetectRepeatedLines(Step):
    name = "detect_repeated_lines"
    phase = "pre"
    description = "Acha marcas d'água e cabeçalhos/rodapés corridos que se repetem nas páginas."
    params = {
        "watermark_min": 0.80,      # in 80%+ of the pages = watermark (removed anywhere in a line)
        "header_min": 0.35,         # in 35%+ = running header (removed only as a whole line)
        "height_tolerance": 0.02,   # fraction of the page height for "same place on every page"
        "same_height_min": 0.8,     # share of occurrences at the most common height
        "min_pdf_pages": 10,
        "sample_size": 60,
        "min_length": 4,
        "max_length": 80,
    }
    provides = {"repeated_lines"}

    def run(self, ctx, doc):
        ctx.data["repeated_lines"] = self.detect(ctx.reader)

    def detect(self, reader):
        p = self.p
        n = len(reader.pages)
        if n < p.min_pdf_pages:
            return []
        sample = sample_pages(n, p.sample_size) if n > p.sample_size else list(range(1, n + 1))
        count, original, heights = Counter(), {}, {}
        for page in sample:
            keys = {}
            for line, y in lines_with_position(reader.pages[page - 1]):
                if p.min_length <= len(line) <= p.max_length:
                    key = repeated_key(line)
                    keys.setdefault(key, round(y / p.height_tolerance))
                    original.setdefault(key, line)
            count.update(keys.keys())
            for key, band in keys.items():
                heights.setdefault(key, Counter())[band] += 1
        found = []
        for key, k in count.most_common():
            fraction = k / len(sample)
            if fraction < p.header_min:
                break
            if not can_be_repeated(key):
                continue
            if fraction >= p.watermark_min:
                found.append((original[key], key, fraction, "watermark"))
            elif heights[key].most_common(1)[0][1] >= p.same_height_min * k:
                found.append((original[key], key, fraction, "header"))
        return found
