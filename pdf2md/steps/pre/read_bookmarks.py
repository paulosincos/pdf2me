"""read_bookmarks - PDF bookmarks, the most reliable source of heading levels.

Provides ``bookmarks`` (list of pdf.bookmarks.Bookmark). Disable it to infer
levels only from font sizes (old ``--sem-marcadores``).
"""

from __future__ import annotations

from ...pdf.bookmarks import read_bookmarks
from ...step import Step, register


@register
class ReadBookmarks(Step):
    name = "read_bookmarks"
    phase = "pre"
    description = "Lê os marcadores (bookmarks) do PDF: título, nível e página."
    params = {"min_per_level": 3}   # base depth = shallowest with this many bookmarks
    provides = {"bookmarks"}

    def run(self, ctx, doc):
        ctx.data["bookmarks"] = read_bookmarks(ctx.reader, self.p.min_per_level)
