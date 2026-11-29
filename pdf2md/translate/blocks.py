"""The Markdown as a list of segments.

The text is cut at blank lines (the separators are kept), and each chunk is
split into segments: the translatable text and the markup around it (``#``
of a heading, ``- `` of a list item, ``> `` of a callout, ``|`` of a table
cell). Joining ``prefix + text + suffix`` of every segment gives back the
original text byte for byte; a translation only replaces ``text``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..document import RE_PAGE_MARKER

RE_HEADING = re.compile(r"^(#{1,6}[ \t]+)(.*?)([ \t]*)$")
RE_LIST = re.compile(r"^([ \t]*(?:[-*+]|\d{1,3}[.)])[ \t]+)(.*?)([ \t]*)$")
RE_QUOTE = re.compile(r"^(>[ \t]?)(.*)$")
RE_CALLOUT = re.compile(r"^(>[ \t]?\[![^\]]+\][+-]?[ \t]*)(.*?)([ \t]*)$")
RE_IMAGE_LINE = re.compile(r"^!\[[^\]]*\]\([^)]*\)[ \t]*$")
RE_TABLE_RULE = re.compile(r"^\|?[\s:|-]+\|?$")
RE_HTML_COMMENT = re.compile(r"^<!--.*-->$")
RE_RULE = re.compile(r"^([-*_][ \t]*){3,}$")
RE_DICE = re.compile(r"\b\d*d\d+\b", re.IGNORECASE)


@dataclass
class Segment:
    kind: str          # heading | paragraph | item | cell | callout_title | callout | keep
    prefix: str
    text: str          # the translatable part ("" for keep)
    suffix: str = ""
    section: str = ""  # heading of the section it is in (context for the model)
    page: int | None = None   # printed page (last page marker before it)
    translation: str | None = None   # with tags until assembled (None = keep the original)
    status: str = ""   # "" | direct | model | cache | failed | out_of_range
    notes: list[str] = field(default_factory=list)
    protected: str = ""                          # text with tags (protect.py)
    table: dict = field(default_factory=dict)    # to restore the tags
    hits: list = field(default_factory=list)     # glossary terms found (lookup.Hit)
    attempt: str = ""                            # last rejected translation (report)

    @property
    def translatable(self) -> bool:
        """Has letters outside dice ("2d6+1" alone is not sent to the model)."""
        if self.kind == "keep" or not self.text.strip():
            return False
        return any(c.isalpha() for c in RE_DICE.sub("", self.text))

    def render(self, translated: bool = True) -> str:
        body = self.translation if translated and self.translation is not None else self.text
        return self.prefix + body + self.suffix


def split(text: str) -> list[Segment]:
    """Segments of a Markdown (see the module doc)."""
    out: list[Segment] = []
    section = ""
    page = None
    parts = re.split(r"(\n[ \t]*\n+)", text)
    for k, chunk in enumerate(parts):
        if k % 2 == 1 or not chunk:           # separator
            if chunk:
                out.append(Segment("keep", chunk, ""))
            continue
        body = chunk.rstrip("\n")
        tail = chunk[len(body):]               # the end of the file
        m = RE_PAGE_MARKER.match(body.strip())
        if m:
            page = int(m.group(1))
        if body:
            for seg in _chunk(body):
                if seg.kind == "heading":
                    section = seg.text
                seg.section = section
                seg.page = page
                out.append(seg)
        if tail:
            out.append(Segment("keep", tail, ""))
    return out


def join(segments: list[Segment], translated: bool = True) -> str:
    return "".join(s.render(translated) for s in segments)


def _chunk(chunk: str) -> list[Segment]:
    lines = chunk.split("\n")
    first = lines[0].strip()
    if len(lines) == 1:
        if RE_PAGE_MARKER.match(first) or RE_IMAGE_LINE.match(first) or RE_HTML_COMMENT.match(first) \
                or RE_RULE.match(first):
            return [Segment("keep", chunk, "")]
        m = RE_HEADING.match(chunk)
        if m:
            return [Segment("heading", m.group(1), m.group(2), m.group(3))]
    if all(line.lstrip().startswith("|") for line in lines if line.strip()):
        return _table(lines)
    if all(line.startswith(">") for line in lines):
        return _quote(lines)
    if all(RE_LIST.match(line) or line.startswith((" ", "\t")) for line in lines) and RE_LIST.match(lines[0]):
        return _lines(lines, RE_LIST, "item")
    if len(lines) > 1 and any(RE_LIST.match(line) for line in lines[1:]):
        # paragraph followed by list items without a blank line between them
        return _mixed(lines)
    return [Segment("paragraph", "", chunk)]


def _with_newlines(segs: list[Segment]) -> list[Segment]:
    """Puts the line breaks between the segments of one chunk."""
    out = []
    for k, s in enumerate(segs):
        out.append(s)
        if k < len(segs) - 1:
            out.append(Segment("keep", "\n", ""))
    return out


def _lines(lines: list[str], regex, kind: str) -> list[Segment]:
    segs = []
    for line in lines:
        m = regex.match(line)
        if m and m.group(2).strip():
            segs.append(Segment(kind, m.group(1), m.group(2), m.group(3)))
        elif line.strip():
            lead = line[:len(line) - len(line.lstrip())]
            segs.append(Segment(kind, lead, line[len(lead):]))
        else:
            segs.append(Segment("keep", line, ""))
    return _with_newlines(segs)


def _mixed(lines: list[str]) -> list[Segment]:
    segs = []
    for line in lines:
        m = RE_LIST.match(line)
        if m and m.group(2).strip():
            segs.append(Segment("item", m.group(1), m.group(2), m.group(3)))
        elif line.strip():
            segs.append(Segment("paragraph", "", line))
        else:
            segs.append(Segment("keep", line, ""))
    return _with_newlines(segs)


def _table(lines: list[str]) -> list[Segment]:
    segs = []
    for line in lines:
        if not line.strip() or RE_TABLE_RULE.match(line.strip()):
            segs.append(Segment("keep", line, ""))
            continue
        cells = re.split(r"(\|)", line)
        row = []
        for c in cells:
            if c == "|" or not c.strip():
                row.append(Segment("keep", c, ""))
            else:
                lead = c[:len(c) - len(c.lstrip())]
                trail = c[len(c.rstrip()):]
                row.append(Segment("cell", lead, c.strip(), trail))
        segs.append(row)
    out: list[Segment] = []
    for k, row in enumerate(segs):
        out.extend(row if isinstance(row, list) else [row])
        if k < len(segs) - 1:
            out.append(Segment("keep", "\n", ""))
    return out


def _quote(lines: list[str]) -> list[Segment]:
    segs = []
    for line in lines:
        m = RE_CALLOUT.match(line)
        if m:
            segs.append(Segment("callout_title", m.group(1), m.group(2), m.group(3))
                        if m.group(2).strip() else Segment("keep", line, ""))
            continue
        q = RE_QUOTE.match(line)
        inner = q.group(2)
        if not inner.strip():
            segs.append(Segment("keep", line, ""))
            continue
        lm = RE_LIST.match(inner)
        if lm and lm.group(2).strip():
            segs.append(Segment("callout", q.group(1) + lm.group(1), lm.group(2), lm.group(3)))
        else:
            hm = RE_HEADING.match(inner)
            if hm:
                segs.append(Segment("callout", q.group(1) + hm.group(1), hm.group(2), hm.group(3)))
            else:
                segs.append(Segment("callout", q.group(1), inner))
    return _with_newlines(segs)


__all__ = ["Segment", "split", "join"]
