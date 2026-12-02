"""Sections of a converted Markdown: heading, level, page and the text below.

The headings come from the Markdown (both editions are converted by pdf2md),
because the PDF bookmarks of some editions are shallow (Deadlands EN: 2
levels). The bookmarks are used only to recover the case of headings printed in
capitals ("AMBIDESTRO" -> "Ambidestro").
"""

from __future__ import annotations

import html
import re
from collections import Counter
from dataclasses import dataclass, field

from ..document import RE_HEADING, RE_PAGE_MARKER
from ..text import compact, normalize, similar

RE_IMAGE = re.compile(r"^!\[[^\]]*\]\([^)]*\)\s*$")
# dice, signed modifiers and plain numbers (anchors that do not depend on language)
RE_DICE = re.compile(r"(?<![\w])(\d*)d(\d+)(?:\s*([+\-−–])\s*(\d+))?(?![\w])", re.IGNORECASE)
RE_SIGNED = re.compile(r"(?<![\w\d])([+\-−–])\s?(\d+)(?![\d])")
RE_NUMBER = re.compile(r"(?<![\w\d.,])(\d+(?:[.,]\d+)?)(?![\d])")
# page references differ between editions: not anchors ("veja pág. 117", "page 24", "p. 3")
RE_PAGE_REF = re.compile(r"\b(?:p[áa]g(?:ina)?s?|pages?|pp?)\.?\s*\d+(?:\s*[-–e&,]\s*\d+)*",
                         re.IGNORECASE)


@dataclass
class Section:
    index: int
    title: str               # heading text as in the Markdown
    level: int
    page: int | None         # printed page (from the page markers)
    body: str = ""           # text until the next heading (without images/markers)
    line: int = 0            # line of the heading in the Markdown (1-based)
    display: str = ""        # title with the case of the book (see recase)
    children: list[int] = field(default_factory=list)
    parent: int | None = None

    @property
    def name(self) -> str:
        return self.display or self.title


def parse_sections(text: str, body_heading_prefixes=()) -> list[Section]:
    """Headings in order. A heading starting with one of ``body_heading_prefixes``
    (e.g. "Requisitos:") is part of the body of the previous section: the
    converter sometimes turns that line into a heading."""
    prefixes = tuple(normalize(p) for p in body_heading_prefixes)
    sections: list[Section] = []
    page = None
    body: list[str] = []

    def close():
        if sections:
            sections[-1].body = "\n".join(body).strip()

    for n, raw in enumerate(text.split("\n"), 1):
        line = raw.strip()
        m = RE_PAGE_MARKER.match(line)
        if m:
            page = int(m.group(1))
            continue
        h = RE_HEADING.match(line)
        if h and not (prefixes and normalize(h.group(2)).startswith(prefixes)):
            close()
            body = []
            sections.append(Section(len(sections), h.group(2).strip().strip("*").strip(),
                                    len(h.group(1)), page, line=n))
            continue
        if h:
            line = h.group(2)
        if not line or RE_IMAGE.match(line):
            continue
        body.append(line)
    close()
    _build_tree(sections)
    return sections


def _build_tree(sections: list[Section]) -> None:
    stack: list[Section] = []
    for s in sections:
        while stack and stack[-1].level >= s.level:
            stack.pop()
        if stack:
            s.parent = stack[-1].index
            stack[-1].children.append(s.index)
        stack.append(s)


def anchors(text: str) -> Counter:
    """Language-independent tokens of a text: dice ("d6", "2d6+1"), signed
    modifiers ("+2", "-1") and numbers. Thousands separators and minus signs
    are unified (PT "1.000" = EN "1,000"; "−2" = "-2")."""
    out: Counter = Counter()
    text = RE_PAGE_REF.sub(" ", text)
    for m in RE_DICE.finditer(text):
        sign = "-" if m.group(3) in ("-", "−", "–") else "+"
        out[f"{m.group(1)}d{m.group(2)}" + (f"{sign}{m.group(4)}" if m.group(3) else "")] += 1
    cleaned = RE_DICE.sub(" ", text)
    for m in RE_SIGNED.finditer(cleaned):
        out[("-" if m.group(1) != "+" else "+") + m.group(2)] += 1
    cleaned = RE_SIGNED.sub(" ", cleaned)
    for m in RE_NUMBER.finditer(cleaned):
        out[m.group(1).replace(",", "").replace(".", "")] += 1
    return out


def word_count(text: str) -> int:
    return len(text.split())


# --- case of headings --------------------------------------------------------

SMALL_WORDS = {"en": {"a", "an", "and", "as", "at", "by", "for", "from", "in", "into", "of", "on",
                 "or", "the", "to", "vs", "with"},
          "pt": {"a", "à", "ao",   # PT stopwords (book text)
                 "aos", "as", "às", "com", "da", "das", "de", "do", "dos", "e",
                 "em", "na", "nas", "no", "nos", "o", "os", "ou", "para", "por", "sem", "um",
                 "uma"}}


def _is_capitals(title: str) -> bool:
    letters = [c for c in title if c.isalpha()]
    return bool(letters) and sum(c.isupper() for c in letters) >= 0.8 * len(letters)


def same_heading(bookmark: str, heading: str, max_prefix: int = 2) -> bool:
    """The bookmark is the heading: equal after normalizing, or the heading has
    at most ``max_prefix`` stray letters in front (an icon read as text: "D D
    Vampire", "Wvampiro Ancião"). Never a part of a longer heading ("Dodge" is
    not "Improved Dodge")."""
    b, h = compact(bookmark), compact(heading)
    return bool(b) and (b == h or (h.endswith(b) and len(h) - len(b) <= max_prefix))


def recase(sections: list[Section], bookmarks, pdf_offset: int, full_text: str, lang: str,
           max_page_distance: int = 2, max_prefix: int = 2) -> None:
    """Fills ``display``: the heading as written in the book.

    1. A similar bookmark at most ``max_page_distance`` pages away gives the
       spelling (bookmarks are clean: the heading may carry an icon read as
       letters, "Wvampiro Ancião" x bookmark "Vampiro Ancião").
    2. Otherwise a heading in capitals takes the most frequent non-capital
       spelling of the same words in the running text, or title case."""
    by_page: dict[int, list] = {}
    for b in bookmarks:
        by_page.setdefault(b.pdf_page, []).append(b)
    index = WordIndex(full_text)
    for s in sections:
        title = html.unescape(s.title)
        found = None
        if s.page is not None:
            pdf = s.page + pdf_offset
            for d in sorted(range(-max_page_distance, max_page_distance + 1), key=abs):
                for b in by_page.get(pdf + d, []):
                    if same_heading(b.title, title, max_prefix) and not _is_capitals(b.title):
                        found = b.title
                        break
                if found:
                    break
        if not found and _is_capitals(title):
            found = _from_text(title, index) or title_case(title, lang)
        s.display = found or title


RE_WORD = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")


class WordIndex:
    """Words of a text (in order) and, for each lowercase word, where it occurs:
    finds every spelling of a phrase without scanning the text again."""

    def __init__(self, text: str):
        self.words = RE_WORD.findall(text)
        self.lower = [w.lower() for w in self.words]
        self.where: dict[str, list[int]] = {}
        for k, w in enumerate(self.lower):
            self.where.setdefault(w, []).append(k)

    def spellings(self, phrase: str) -> Counter:
        target = [w.lower() for w in RE_WORD.findall(phrase)]
        out: Counter = Counter()
        if not target:
            return out
        n = len(target)
        for k in self.where.get(target[0], []):
            if self.lower[k:k + n] == target:
                out[" ".join(self.words[k:k + n])] += 1
        return out


def _from_text(title: str, index: WordIndex) -> str | None:
    """Most frequent spelling of the heading words in the running text, ignoring
    capitals and all-lowercase occurrences."""
    found = Counter({s: c for s, c in index.spellings(title).items()
                     if not _is_capitals(s) and not s.islower()})
    if not found:
        return None
    best = iter(found.most_common(1)[0][0].split(" "))
    # only the case of each word changes: punctuation and hyphens of the heading
    # stay ("CONTRA-ATAQUE" -> "Contra-Ataque", "ROCK AND ROLL!" -> "Rock and Roll!")
    return RE_WORD.sub(lambda m: next(best), title)


def title_case(title: str, lang: str) -> str:
    small = SMALL_WORDS.get(lang, set())
    words = title.lower().split()
    out = []
    for k, w in enumerate(words):
        core = w.strip("()[]\"'“”")
        if k and core in small:
            out.append(w)
        else:
            i = next((j for j, c in enumerate(w) if c.isalpha()), None)
            out.append(w if i is None else w[:i] + w[i].upper() + w[i + 1:])
    return " ".join(out)


__all__ = ["Section", "parse_sections", "anchors", "word_count", "recase", "title_case",
           "similar"]
