"""move_boxes - when a box split a sentence of the main text (A without final
punctuation, B starting in lowercase), asks the model whether A+B is one
continuous sentence. YES: joins A+B and puts the box(es) right after. NO or
doubt: changes nothing. Never runs in images mode "ocr" (the model is not
used). README.md, "Step rules".
"""

from __future__ import annotations

import re
import unicodedata

from ...document import RE_PAGE_MARKER
from ...step import Step, register

PROMPT_CONTINUITY = (
    "In a book, a sidebar box interrupted the main text. Below are the END of a "
    "paragraph and the START of the text that comes after the box.\n\n"
    "END: «{a}»\n\nSTART: «{b}»\n\n"
    "Is the START the direct continuation of the same sentence as the END (the sentence was split in two)? "
    "Answer only YES or NO."
)


def running_text(block: str) -> bool:
    b = block.strip()
    return bool(b) and not (b.startswith(("#", ">", "|", "!", "<!--", "`📄", "- ", "* "))
                            or RE_PAGE_MARKER.match(b))


def candidates(blocks):
    """(i_a, [i_callouts], i_b): paragraph A without final punctuation, one or more
    callouts (and page markers) and a paragraph B starting in lowercase."""
    found = []
    for i, block in enumerate(blocks):
        if not block.startswith("> [!note]") or i == 0 or blocks[i - 1].startswith("> [!note]"):
            continue
        a = blocks[i - 1]
        j = i
        while j < len(blocks) and (blocks[j].startswith("> [!note]") or RE_PAGE_MARKER.match(blocks[j].strip())):
            j += 1
        if j >= len(blocks):
            continue
        b = blocks[j]
        if not (running_text(a) and running_text(b)):
            continue
        if re.search(r"[.!?:;…\"”»)\]*]\s*$", a.strip()):
            continue
        if not re.match(r"^[a-zà-ÿ(,]", b.strip()):
            continue
        found.append((i - 1, list(range(i, j)), j))
    return found


@register
class MoveBoxes(Step):
    name = "move_boxes"
    phase = "output"
    view = "text"
    engines = {"docling"}
    description = "Takes a box out of the middle of a split sentence, if the model confirms the continuation."
    params = {"max_queries": 40, "context_chars": 300}
    after = {"box_callouts"}

    def run(self, ctx, doc):
        if ctx.services["images"]["mode"] == "ocr" or "> [!note]" not in doc.text:
            return doc
        print("Checking boxes that split sentences (asking the model)...")
        try:   # optional: an error here must not lose hours of conversion
            doc.text = self.move(doc.text, ctx.report, ctx.llm("text").ask)
        except Exception as error:
            print(f"Warning: moving boxes failed ({error}); boxes kept in place.")
        return doc

    def move(self, md, rep, ask):
        blocks = re.split(r"\n{2,}", md)
        found = candidates(blocks)
        if not found:
            return md
        join, queries, n = {}, 0, self.p.context_chars
        for ia, middle, ib in found:
            if queries >= self.p.max_queries:
                rep.add(f"Limit of {self.p.max_queries} queries for moving boxes reached; "
                        "the rest were not evaluated.")
                break
            a, b = blocks[ia].strip(), blocks[ib].strip()
            queries += 1
            try:
                answer = ask(PROMPT_CONTINUITY.format(a=a[-n:], b=b[:n]))
            except Exception as error:
                rep.add(f"Box not moved (model failed: {error}): '{b[:50]}…'")
                continue
            r = unicodedata.normalize("NFKD", answer).encode("ascii", "ignore").decode().strip().upper()
            if re.match(r"^YES\b", r):
                join[ia] = (middle, ib)
                rep.review(f"box moved after the sentence it split: '…{a[-40:]}' + '{b[:40]}…'")
            else:
                rep.add(f"Box kept (model answered '{answer[:20]}'): '…{a[-40:]}' / '{b[:40]}…'")
        if not join:
            return md
        out, skip = [], set()
        for i, block in enumerate(blocks):
            if i in skip:
                continue
            if i in join:
                middle, ib = join[i]
                a, b = block.rstrip(), blocks[ib].strip()
                out.append(a[:-1] + b if re.search(r"[a-zà-ÿ]-$", a) else f"{a} {b}")
                out += [blocks[k] for k in middle]
                skip.update(middle)
                skip.add(ib)
                continue
            out.append(block)
        return "\n\n".join(out)
