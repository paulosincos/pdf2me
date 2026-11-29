"""Inline Markdown replaced by tags the model must keep.

- emphasis keeps its text translatable: ``**Agility**`` -> ``<b>Agility</b>``,
  ``*text*`` -> ``<i>text</i>``;
- what must not change becomes an atomic tag: images, links, wikilinks, code
  spans (``📄 Pág. N`` markers too), HTML, box marks -> ``<x1/>``, ``<x2/>``...;
  a link keeps its text translatable: ``[text](url)`` -> ``<a1>text</a1>``.

``restore`` puts the Markdown back; ``tags`` lists the tags of a text, to check
that the translation kept all of them.
"""

from __future__ import annotations

import re
from collections import Counter

RE_ATOMIC = re.compile(
    r"!\[[^\]]*\]\([^)]*\)"            # image
    r"|\[\[[^\]]+\]\]"                 # wikilink
    r"|`[^`\n]+`"                      # code (page markers)
    r"|<[^<>\n]+>"                     # HTML
    r"|⟦[^⟧]*⟧"                        # internal marks
    r"|https?://\S+"                   # bare URL
)
RE_LINK = re.compile(r"\[([^\]\n]+)\]\(([^)\s]+)\)")
RE_BOLD = re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*|__(?=\S)(.+?)(?<=\S)__")
RE_ITALIC = re.compile(r"(?<![\w*])\*(?=\S)([^*\n]+?)(?<=\S)\*(?![\w*])"
                       r"|(?<![\w_])_(?=\S)([^_\n]+?)(?<=\S)_(?![\w_])")
RE_TAG = re.compile(r"</?(?:b|i|a\d+)>|<x\d+/>")


def protect(text: str) -> tuple[str, dict[str, str]]:
    """(text with tags, table to restore). Tags are numbered per text."""
    table: dict[str, str] = {}
    counter = [0]

    def atomic(m):
        counter[0] += 1
        key = f"<x{counter[0]}/>"
        table[key] = m.group(0)
        return key

    out = RE_ATOMIC.sub(atomic, text)

    def link(m):
        counter[0] += 1
        key = f"a{counter[0]}"
        table[key] = m.group(2)
        return f"<{key}>{m.group(1)}</{key}>"

    out = RE_LINK.sub(link, out)
    out = RE_BOLD.sub(lambda m: f"<b>{m.group(1) or m.group(2)}</b>", out)
    out = RE_ITALIC.sub(lambda m: f"<i>{m.group(1) or m.group(2)}</i>", out)
    return out, table


def restore(text: str, table: dict[str, str]) -> str:
    out = text
    for key, original in table.items():
        if key.startswith("<x"):
            out = out.replace(key, original)
        else:
            out = re.sub(rf"<{key}>(.*?)</{key}>", lambda m, u=original: f"[{m.group(1)}]({u})", out)
    out = out.replace("<b>", "**").replace("</b>", "**")
    out = out.replace("<i>", "*").replace("</i>", "*")
    return out


def tags(text: str) -> Counter:
    return Counter(RE_TAG.findall(text))


def strip_tags(text: str) -> str:
    """Text without the tags (for the checks: length, English words...)."""
    return RE_TAG.sub("", text)


__all__ = ["protect", "restore", "tags", "strip_tags"]
