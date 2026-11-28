"""Markdown document passed between steps.

A document has two interchangeable views:

- ``text``: the whole Markdown as one string;
- ``pages``: a list of :class:`Page`, split at the page markers.

Converting between views is done only when a step asks for the other view, and
uses exactly the split/join rules of the v2 prototype, so a step never changes
the text unless it means to. Steps may mutate ``pages`` in place.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

PAGE_MARKER = "`📄 Pág. {}`"
RE_PAGE_MARKER = re.compile(r"^`?📄\s*`?Pág\.\s*(\d+)`?\s*$")
RE_HEADING = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")


@dataclass
class Page:
    pdf_page: int | None          # 1-based PDF page; None = content before any marker
    lines: list[str] = field(default_factory=list)


def split_pages(text: str, offset: int) -> list[Page]:
    pages = [Page(None)]
    for line in text.split("\n"):
        m = RE_PAGE_MARKER.match(line.strip())
        if m:
            pages.append(Page(int(m.group(1)) + offset))
        else:
            pages[-1].lines.append(line)
    # content before the 1st marker belongs to the first PDF pages
    if pages[0].lines and pages[0].pdf_page is None:
        pages[0].pdf_page = 1
    return pages


def join_pages(pages: list[Page], offset: int) -> str:
    parts = []
    for page in pages:
        body = "\n".join(page.lines).strip("\n")
        if page.pdf_page is not None and page.pdf_page - offset > 0:
            parts.append(PAGE_MARKER.format(page.pdf_page - offset))
        if body:
            parts.append(body)
    return "\n\n".join(parts) + "\n"


class Document:
    def __init__(self, text: str, offset: int = 0):
        self.offset = offset
        self._text: str | None = text
        self._pages: list[Page] | None = None

    # -- views ---------------------------------------------------------------
    @property
    def text(self) -> str:
        if self._pages is not None:
            self._text = join_pages(self._pages, self.offset)
            self._pages = None
        return self._text

    @text.setter
    def text(self, value: str) -> None:
        self._text, self._pages = value, None

    @property
    def pages(self) -> list[Page]:
        if self._pages is None:
            self._pages = split_pages(self._text, self.offset)
            self._text = None
        return self._pages

    @property
    def view(self) -> str:
        return "pages" if self._pages is not None else "text"

    def book_page(self, page: Page) -> int | None:
        return None if page.pdf_page is None else page.pdf_page - self.offset
