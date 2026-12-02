"""Prompt, call and answer of the translation model.

Segments go in batches (same section, up to ``batch_words`` words) as a JSON
list; the model answers with a JSON list of the same length. The section
heading and the previous translated text go along as read-only context, with
only the glossary terms found in the batch. An answer that is not a list of
the right length is a failure of the whole batch (never guessed).
"""

from __future__ import annotations

import json
import re

PROMPT_VERSION = "2"

SYSTEM = (
    "You are a professional translator of tabletop RPG books, from English into Brazilian Portuguese. "
    "You translate with complete fidelity: you never summarise, omit, add or explain anything."
)

RULES = """Rules:
- Write in Brazilian Portuguese; address the reader as "você".
- Use EXACTLY the glossary translations for game terms, with the same capitalisation as the original (a capitalised term stays capitalised); inflect only gender and number when the sentence requires it.
- Terms marked "do not translate" stay as they are.
- Numbers, dice (d6, 2d8+1) and modifiers (+2, −1) stay identical.
- Keep the tags <b>, </b>, <i>, </i>, <aN>, </aN> and <xN/> exactly, in the corresponding place.
- Answer ONLY with a JSON list of strings, with the same number of items and in the same order as the input. Nothing before or after."""


def build_prompt(items: list[str], section: str, previous: str, glossary: list[tuple[str, str, str]],
                 problems: list[str] | None = None) -> str:
    """``glossary``: (en, pt, status) of the terms found in the batch."""
    parts = []
    if section:
        parts.append(f"Book section: {section}")
    if previous:
        parts.append("Previous passage, already translated (context only; do NOT translate it again):\n"
                     + previous)
    if glossary:
        lines = []
        for en, pt, status in glossary:
            lines.append(f"- {en} → do not translate" if status == "keep" else f"- {en} → {pt}")
        parts.append("Official glossary:\n" + "\n".join(lines))
    parts.append(RULES)
    if problems:
        parts.append("Attention: the previous attempt had these problems; fix them:\n"
                     + "\n".join(f"- {p}" for p in problems))
    parts.append(f"Translate the {len(items)} items of this JSON list:\n"
                 + json.dumps(items, ensure_ascii=False, indent=0))
    return "\n\n".join(parts)


def parse_answer(answer: str, n: int) -> list[str] | None:
    """The JSON list of the answer, or None (wrong length, not a list...)."""
    text = answer.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start, end = text.find("["), text.rfind("]")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(data, list) or len(data) != n or not all(isinstance(x, str) for x in data):
        return None
    return data


def max_tokens_for(items: list[str]) -> int:
    words = sum(len(x.split()) for x in items)
    return min(6000, 200 + int(words * 3.0))


__all__ = ["PROMPT_VERSION", "SYSTEM", "build_prompt", "parse_answer", "max_tokens_for"]
