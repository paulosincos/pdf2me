"""assemble_translation - the translated Markdown (and the side-by-side file)."""

from __future__ import annotations

from collections import Counter

from ...document import Document
from ...step import Step, register
from ...translate.blocks import join
from ...translate.protect import restore


@register
class AssembleTranslation(Step):
    name = "assemble_translation"
    phase = "output"
    description = ("Puts the markup back and assembles the translated Markdown; an untranslated segment "
                   "stays in the original. Optional: side-by-side file (EN | PT) for review.")
    params = {"side_by_side": False}
    requires = frozenset({"segments"})

    def run(self, ctx, doc):
        segments = ctx.data["segments"]
        for s in segments:
            if s.translation is not None and s.table:
                s.translation = restore(s.translation, s.table)
        text = join(segments)
        status = Counter(s.status or "untranslated" for s in segments if s.translatable)
        ctx.report.add("segmentos: " + ", ".join(f"{n} {k}" for k, n in sorted(status.items())))
        if self.p.side_by_side and ctx.output_md is not None:
            path = ctx.output_md.with_name(ctx.output_md.name.replace(".pt.md", "") + ".side-by-side.md")
            path.write_text(side_by_side(segments), encoding="utf-8")
            print(f"Side by side: {path}")
        return Document(text, doc.offset)


def side_by_side(segments) -> str:
    """The translated text with the original of each translated paragraph,
    heading and item as a quote right above it (tables only translated)."""
    out = []
    for s in segments:
        if s.translatable and s.translation is not None and s.kind in ("heading", "paragraph", "item",
                                                                       "callout", "callout_title"):
            original = s.text.replace("\n", " ")
            out.append(f"> EN: {original}\n\n")
        out.append(s.render())
    return "".join(out)
