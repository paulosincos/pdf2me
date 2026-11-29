"""Conversion report: every change a step makes, and what needs human review.

Entries keep the step that produced them. Written as plain text (one line per
entry, ``[REVISAR]`` prefix for review items - same format as the v2 report)
and as JSON Lines for tooling. By default only the review items are written
(config ``"report": {"level": "review"}``); ``"all"`` writes every change.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from .text import RE_BOX_MARK

REVIEW_PREFIX = "[REVISAR] "
LEVELS = ("review", "all")


@dataclass
class Entry:
    step: str
    message: str
    review: bool = False
    page: int | None = None      # printed page, when known

    def as_text(self) -> str:
        return (REVIEW_PREFIX if self.review else "") + self.message


class Report:
    def __init__(self):
        self.entries: list[Entry] = []
        self.current_step = "-"

    def add(self, message: str, *, review: bool = False, page: int | None = None) -> None:
        # box marks are internal: never shown in the report
        self.entries.append(Entry(self.current_step, RE_BOX_MARK.sub("", message), review, page))

    def review(self, message: str, *, page: int | None = None) -> None:
        self.add(message, review=True, page=page)

    def extend_legacy(self, lines: list[str]) -> None:
        """Lines in the v2 format ("[REVISAR] ..." marks review)."""
        for line in lines:
            if line.startswith(REVIEW_PREFIX):
                self.review(line[len(REVIEW_PREFIX):])
            else:
                self.add(line)

    @property
    def review_count(self) -> int:
        return sum(e.review for e in self.entries)

    def to_text(self, entries: list[Entry] | None = None) -> str:
        entries = self.entries if entries is None else entries
        return "\n".join(e.as_text() for e in entries) + "\n"

    def write(self, base: Path, level: str = "review") -> tuple[Path, Path]:
        """``level``: "review" writes only the review items (default); "all" writes
        every change, too (PDF2MD.md §4.1)."""
        if level not in LEVELS:
            raise ValueError(f"nível do relatório deve ser {' ou '.join(LEVELS)}, recebeu {level!r}")
        entries = self.entries if level == "all" else [e for e in self.entries if e.review]
        txt = base.with_suffix(".relatorio.txt")
        jsonl = base.with_suffix(".relatorio.jsonl")
        text = self.to_text(entries)
        if level != "all":
            omitted = len(self.entries) - len(entries)
            text = (f"# {len(entries)} itens para revisar; {omitted} alterações automáticas "
                    f"omitidas (veja tudo com --report all)\n") + text
        txt.write_text(text, encoding="utf-8")
        jsonl.write_text("".join(json.dumps(asdict(e), ensure_ascii=False) + "\n"
                                 for e in entries), encoding="utf-8")
        return txt, jsonl
