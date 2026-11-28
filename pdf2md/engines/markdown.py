"""Engine that reads an already converted Markdown (the old ``--so-pos``).

No intermediate: "process" steps are skipped; only pre/post/output run.
The PDF is still used by steps that read it (bookmarks, fonts...).
"""

from __future__ import annotations

from pathlib import Path

from ..document import Document
from .base import Engine, register_engine


@register_engine
class MarkdownEngine(Engine):
    name = "markdown"
    description = "Lê um Markdown já convertido (equivale ao antigo --so-pos)."
    params = {"path": ""}

    def load(self, ctx) -> None:
        path = Path(self.p["path"])
        if not path.is_file():
            raise FileNotFoundError(f"Markdown não encontrado: {path}")
        ctx.intermediate = None
        ctx.data["source_markdown"] = path.read_text(encoding="utf-8")

    def export(self, ctx) -> Document:
        return Document(ctx.data["source_markdown"], ctx.offset)
