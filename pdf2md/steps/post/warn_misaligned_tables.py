"""warn_misaligned_tables - changes nothing; reports tables the engine may
have read misaligned: a numeric column with many empty cells, or two numbers
in one cell ("49 50"). (README.md, "Step rules")"""

from __future__ import annotations

import re

from ...step import Step, register


@register
class WarnMisalignedTables(Step):
    name = "warn_misaligned_tables"
    phase = "post"
    view = "pages"
    description = "Warning only: tables possibly misaligned by the engine."
    params = {"min_rows": 4, "numeric_share": 0.7, "min_empty": 2, "empty_share": 0.2}
    after = {"rebuild_roll_tables"}

    def run(self, ctx, doc):
        p = self.p
        for page in doc.pages:
            block = []
            for line in page.lines + [""]:
                if line.startswith("|"):
                    block.append(line)
                    continue
                if len(block) >= p.min_rows:
                    data = [[c.strip() for c in l.strip().strip("|").split("|")] for l in block[2:]]
                    reasons = []
                    for col in range(min(len(d) for d in data)):
                        values = [d[col] for d in data]
                        filled = [v for v in values if v]
                        numeric = [v for v in filled if re.fullmatch(r"[\d\s\-–]+", v)]
                        if filled and len(numeric) >= p.numeric_share * len(filled):
                            empty = len(values) - len(filled)
                            if empty >= max(p.min_empty, p.empty_share * len(values)):
                                reasons.append(f"{empty} empty cells in a numeric column")
                            if any(re.fullmatch(r"\d+\s+\d+", v) for v in filled):
                                reasons.append("two numbers in the same cell")
                    if reasons:
                        ctx.report.review(f"PDF p. {page.pdf_page}: table possibly misaligned "
                                          f"({'; '.join(sorted(set(reasons)))}): '{block[0][:60].strip()}…'")
                block = []
        return doc
