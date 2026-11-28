"""Engine interface: the swappable part that reads the PDF.

An engine turns the PDF into an engine-specific *intermediate* (``load``),
which "process" steps declared for that engine may refine, and then into the
Markdown :class:`Document` (``export``).

Contract of the exported Markdown (every engine must follow it, the post
steps rely on it):

- one page marker line (``document.PAGE_MARKER``) before each page's content,
  with the printed page number (PDF page - offset);
- headings as ``#`` lines (any level; post steps fix the levels);
- tables as Markdown tables; images as ``![...](<name>_files/...)``;
- floating boxes wrapped by box marks (``⟦Qn⟧``), turned into callouts by the
  output steps.
"""

from __future__ import annotations

from typing import ClassVar

from ..document import Document

ENGINES: dict[str, type["Engine"]] = {}


class Engine:
    name: ClassVar[str]
    description: ClassVar[str] = ""
    params: ClassVar[dict] = {}
    needs_pdf: ClassVar[bool] = True

    def __init__(self, **overrides):
        unknown = set(overrides) - set(self.params)
        if unknown:
            raise ValueError(f"motor '{self.name}': parâmetro(s) desconhecido(s): {sorted(unknown)}")
        self.p = {**self.params, **overrides}

    def load(self, ctx) -> None:
        """Read the source and set ``ctx.intermediate``."""
        raise NotImplementedError

    def export(self, ctx) -> Document:
        raise NotImplementedError


def register_engine(cls):
    ENGINES[cls.name] = cls
    return cls
