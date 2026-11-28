"""remove_repeated_lines - removes what detect_repeated_lines found.

Watermarks go from anywhere in a line; running headers only as a whole line,
never a heading (nor the line right before a heading: "CAPÍTULO 3" + "# Magia").
Runs before the heading steps: a watermark may be glued to a heading.
The watermark text is never written to the report (buyer's name/e-mail).
Port of v2 ``remover_repetidos`` (PDF2MD.md §5.10).
"""

from __future__ import annotations

import re

from ...document import RE_HEADING
from ...step import Step, register
from ..pre.detect_repeated_lines import repeated_key


def mask(text: str) -> str:
    """For the report: e-mails become <e-mail>."""
    return re.sub(r"[\w.%+-]+@[\w.-]+", "<e-mail>", text)


@register
class RemoveRepeatedLines(Step):
    name = "remove_repeated_lines"
    phase = "post"
    view = "pages"
    description = "Remove marcas d'água e cabeçalhos/rodapés corridos."
    requires = {"repeated_lines"}

    def run(self, ctx, doc):
        repeated = ctx.data["repeated_lines"]
        if not repeated:
            return doc
        marks = [r for r in repeated if r[3] == "watermark"]
        headers = {r[1]: r for r in repeated if r[3] == "header"}
        # watermark: flexible spaces, case-insensitive
        patterns = [(r, re.compile(r"\s*".join(re.escape(c) for c in r[0].replace(" ", "")), re.I))
                    for r in marks]
        removed, kept_headings = {}, {}
        for page in doc.pages:
            lines = page.lines
            new = []
            for k, line in enumerate(lines):
                following = next((l.strip() for l in lines[k + 1:] if l.strip()), "")
                current = line
                for r, pattern in patterns:
                    if pattern.search(current):
                        current = pattern.sub(" ", current)
                        removed[r[0]] = removed.get(r[0], 0) + 1
                if current is not line:
                    current = re.sub(r"(?<=\S) {2,}", " ", current).rstrip()
                    if re.fullmatch(r"\s*(#+|[-*>]|\|?[\s|]*)\s*", current):
                        continue                  # only markup left (e.g. "## ")
                    current = re.sub(r"^(#+|[-*]|>)\s{2,}", r"\1 ", current)
                key = repeated_key(re.sub(r"^\*\*(.*)\*\*$", r"\1", current.strip()))
                if key in headers:
                    if RE_HEADING.match(current.strip()) or RE_HEADING.match(following):
                        kept_headings.setdefault(headers[key][0], []).append(page.pdf_page)
                    else:
                        removed[headers[key][0]] = removed.get(headers[key][0], 0) + 1
                        continue
                new.append(current)
            lines[:] = new
        for text, n in removed.items():
            r = next(x for x in repeated if x[0] == text)
            if r[3] == "watermark":
                ctx.report.review(f"marca d'água removida {n}x (em {r[2]:.0%} das páginas do PDF): "
                                  f"'oculto, {len(text)} caracteres'")
            else:
                ctx.report.review(f"cabeçalho/rodapé corrido removido {n}x (em {r[2]:.0%} das "
                                  f"páginas do PDF): '{mask(text)[:70]}'")
        for text, pages in kept_headings.items():
            ctx.report.review(f"título igual a um cabeçalho corrido mantido (págs. PDF "
                              f"{', '.join(map(str, pages[:8]))}): '{mask(text)[:70]}'")
        return doc
