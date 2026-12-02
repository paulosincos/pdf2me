"""clean_characters - stray glyphs from icon fonts and index leaders.

Input: Document (text). Output: same text without those glyphs.
README.md, "Step rules".

Measured in the 3 Deadlands/SWADE books (2026-11-28):

- "�����" (U+FFFD in a row) = index dot leader, sometimes preceded by \\x08;
- \\x84, \\x83 = list bullet icon ("- \\x84 Text"); \\x90 = icon before a skill
  ("#### \\x90ATLETISMO"); \\x07 = icon in table lists; \\x08 = index separator.

A lone U+FFFD (lost letter) is kept and reported for review.
"""

from __future__ import annotations

import re

from ...step import Step, register

RE_LEADER = re.compile(r"\x08?�{3,}")
RE_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


@register
class CleanCharacters(Step):
    name = "clean_characters"
    phase = "post"
    view = "text"
    description = "Index leaders become a space; special-font icons are removed."
    params = {
        "max_review_items": 20,   # lone "�" listed one by one up to this count
        "review_context": 30,     # characters shown around each "�"
    }

    def run(self, ctx, doc):
        md = doc.text
        n_leaders = len(RE_LEADER.findall(md))
        md = RE_LEADER.sub(" ", md)
        n_control = len(RE_CONTROL.findall(md))
        md = RE_CONTROL.sub(" ", md)
        if n_leaders or n_control:
            # double spaces left by the replacement ("- \x84 Text" -> "- Text"),
            # keeping table alignment (lines with "|") and indentation
            md = "\n".join(
                line if line.startswith("|")
                else re.sub(r"(?<=\S) {2,}(?=\S)", " ",
                            re.sub(r"^(#+|[-*]|>)\s{2,}", r"\1 ", line)).rstrip()
                for line in md.split("\n"))
            md = re.sub(r"^(#+) +(?=\S)", r"\1 ", md, flags=re.M)
            ctx.report.add(f"Odd characters: {n_leaders} index leaders and "
                           f"{n_control} icons/control codes removed")
        leftovers = [m.start() for m in re.finditer("�", md)]
        limit, around = self.p.max_review_items, self.p.review_context
        for pos in leftovers[:limit]:
            snippet = md[max(0, pos - around):pos + around].replace("\n", " ")
            ctx.report.review(f"illegible character (�) in the text: '…{snippet}…'")
        if len(leftovers) > limit:
            ctx.report.review(f"… {len(leftovers) - limit} more illegible characters (�)")
        doc.text = md
        return doc
