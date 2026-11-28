"""box_callouts - blocks marked ⟦Qn⟧ (consecutive, same n) become an Obsidian
callout ``> [!note] Title``. If the box starts with a heading, it becomes the
callout title (also a title split in two lines: "O EFEITO" + "## MORGANA").
Must run after the post steps: they skip lines starting with ">", and the
headings/tables inside boxes must be fixed first. Port of v2
``aplicar_callouts`` (PDF2MD.md §5.6, §5.20).
"""

from __future__ import annotations

import re

from ...document import RE_HEADING
from ...step import Step, register
from ...text import RE_BOX_MARK


@register
class BoxCallouts(Step):
    name = "box_callouts"
    phase = "output"
    view = "text"
    description = "Transforma os quadros flutuantes marcados em callouts do Obsidian."
    params = {"callout_type": "note", "max_split_title": 40}

    def run(self, ctx, doc):
        blocks = re.split(r"\n{2,}", doc.text)
        out, current, content = [], None, []
        kind, max_title = self.p.callout_type, self.p.max_split_title

        def close():
            if current is None:
                return
            m2 = RE_HEADING.match(content[1]) if len(content) > 2 else None
            m1 = RE_HEADING.match(content[0])
            part1 = m1.group(2) if m1 else content[0].strip()
            if (m2 and len(part1) <= max_title and "\n" not in part1 and part1.isupper()
                    and m2.group(2).isupper() and len(m2.group(2)) <= max_title):
                content[:2] = [f"{m2.group(1)} {part1} {m2.group(2)}"]
            m = RE_HEADING.match(content[0])
            if m and len(content) > 1:
                title, body = m.group(2), content[1:]
            else:
                title, body = "", content
            lines = [f"> [!{kind}] {title}".rstrip()]
            for k, block in enumerate(body):
                if k:
                    lines.append(">")
                lines += ["> " + l if l.strip() else ">" for l in block.split("\n")]
            out.append("\n".join(lines))

        for block in blocks:
            m = RE_BOX_MARK.search(block)
            n = int(m.group(1)) if m else None
            clean = RE_BOX_MARK.sub("", block)
            if n is not None and n == current:
                content.append(clean)
                continue
            close()
            if n is None:
                current, content = None, []
                out.append(block)
            else:
                current, content = n, [clean]
        close()
        doc.text = "\n\n".join(out)
        return doc
