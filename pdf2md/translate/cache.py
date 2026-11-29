"""Translations stored per segment (JSON Lines, append only).

Key: model, prompt version, the protected source text and the glossary terms
given to the model. An interrupted run resumes where it stopped; changing a
glossary row redoes only the segments that use it. Only translations that
passed the checks are stored.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def key(model: str, prompt_version: str, text: str, glossary: list[tuple[str, str, str]]) -> str:
    raw = json.dumps([model, prompt_version, text, sorted(glossary)], ensure_ascii=False)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()


class Cache:
    def __init__(self, path: Path | None):
        self.path = Path(path) if path else None
        self.data: dict[str, str] = {}
        if self.path and self.path.is_file():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                try:
                    item = json.loads(line)
                    self.data[item["k"]] = item["t"]
                except (json.JSONDecodeError, KeyError, TypeError):
                    continue           # a line cut by an interruption

    def get(self, k: str) -> str | None:
        return self.data.get(k)

    def put(self, k: str, translation: str) -> None:
        self.data[k] = translation
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"k": k, "t": translation}, ensure_ascii=False) + "\n")


__all__ = ["Cache", "key"]
