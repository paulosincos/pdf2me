"""move_page_markers_out_of_tables - a page marker between two rows of the same
table (table split by a page break) goes right after the table, so the table
is not cut in half. Port of v2 ``tirar_marcadores_de_tabelas``."""

from __future__ import annotations

from ...document import RE_PAGE_MARKER
from ...step import Step, register


@register
class MovePageMarkersOutOfTables(Step):
    name = "move_page_markers_out_of_tables"
    phase = "post"
    view = "text"
    description = "Tira marcadores de página do meio de tabelas (vão para depois delas)."
    after = {"rebuild_roll_tables"}

    def run(self, ctx, doc):
        lines = doc.text.split("\n")
        out, pending = [], []
        for k, line in enumerate(lines):
            if RE_PAGE_MARKER.match(line.strip()):
                prev = next((l for l in reversed(out) if l.strip()), "")
                nxt = next((l for l in lines[k + 1:] if l.strip()), "")
                if prev.startswith("|") and nxt.startswith("|"):
                    pending.append(line)
                    continue
            if pending and not line.startswith("|") and line.strip():
                out += [""] + pending + [""]
                pending = []
            out.append(line)
        out += pending
        doc.text = "\n".join(out)
        return doc
