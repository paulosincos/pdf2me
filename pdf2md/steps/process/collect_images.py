"""collect_images - the images embedded in the PDF: inventory, pre-triage
(keep / discard / doubt with the reason) and the user's decisions (decisions
file and review folder). README.md, "Step rules".

Stores ``ctx.intermediate.images`` (:class:`pdf2md.images.catalog.ImageSet`)
and ``ctx.intermediate.image_files`` (:class:`pdf2md.images.files.ImageFiles`,
which writes the files and the manifest). handle_figures puts the originals
in place of the Docling crops; the export places the rest in the text.

``review``: ``auto`` accepts the pre-triage (doubt kept and listed);
``manual`` / ``doubt`` write the review folder and stop the conversion when
there is none yet (the CLI does it before Docling).
"""

from __future__ import annotations

from ...images.catalog import build, triage_params_of
from ...images.encode import FORMATS
from ...images.files import ImageFiles
from ...images.triage import PARAMS as TRIAGE_PARAMS
from ...step import Step, register

REVIEW_MODES = ("auto", "manual", "doubt")


@register
class CollectImages(Step):
    name = "collect_images"
    phase = "process"
    engines = {"docling"}
    description = "Lists, pre-triages and names the images embedded in the PDF."
    params = {
        **TRIAGE_PARAMS,
        "review": "auto",            # auto | manual | doubt (README.md, "Images")
        "image_format": "webp",      # webp | preserve
        "webp_quality": 92,
        "render_scale": 3.0,         # renders of an area (labels, montages, spreads), x 72 dpi
        "crop_scale": 2.0,           # crops redone by the images command (Docling images_scale)
        "place_in_text": True,       # images Docling missed: after the nearest text above them
    }

    def run(self, ctx, doc):
        p = self.p
        if p.review not in REVIEW_MODES:
            raise ValueError(f"collect_images.review must be one of {REVIEW_MODES}, got {p.review!r}")
        if p.image_format not in FORMATS:
            raise ValueError(f"collect_images.image_format must be one of {FORMATS}, got {p.image_format!r}")
        st = ctx.intermediate
        images = build(ctx.pdf_path, ctx.pages, ctx.offset, ctx.output_md, triage_params_of(p),
                       report=ctx.report)
        st.images = images
        st.image_files = ImageFiles(images, st.image_dir, ctx.output_md, p.image_format,
                                    p.webp_quality, p.render_scale, p.crop_scale)
        st.image_files.place_in_text = p.place_in_text
        counts = images.counts()
        print("Embedded images: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
