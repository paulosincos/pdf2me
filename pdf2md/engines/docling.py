"""Docling engine: PDF -> DoclingDocument (intermediate) -> Markdown.

``load`` converts the PDF (or reads a checkpoint) and creates the
:class:`DoclingState` in ``ctx.intermediate``; "process" steps declared for
"docling" work on it (figures, title banners, boxes); ``export`` writes the
Markdown (see docling_export.py). (README.md, "Engines")

Checkpoint: ``checkpoint_out`` saves the DoclingDocument right after the
conversion (images embedded) as ``<output>.docling.json``; ``checkpoint_in``
reads it instead of converting, so process/post steps can be rerun in
seconds without Docling's conversion (only docling-core is needed).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .base import Engine, register_engine


@dataclass
class DoclingState:
    doc: Any                                   # docling_core DoclingDocument
    image_dir: Path                            # <output stem>_files
    transcriptions: dict = field(default_factory=dict)   # placeholder uri -> Markdown
    stats: dict = field(default_factory=dict)            # printed figure counters
    images: Any = None                         # ImageSet (collect_images)
    image_files: Any = None                    # ImageFiles: files written + manifest
    images_used: set = field(default_factory=set)        # (image id, page) already in the output
    banners: dict = field(default_factory=dict)          # figure index -> (level, title)
    recovered_text: dict = field(default_factory=dict)   # figure index -> real PDF text
    _figures: list | None = None
    hash_info: dict = field(default_factory=dict)        # image md5 -> {"n", "file"}

    @property
    def figures(self) -> list:
        """[(picture, PIL image or None, md5 or None)] of every Docling picture;
        also counts repeated images (frames, headers) in ``hash_info``."""
        if self._figures is None:
            self._figures = []
            for picture in self.doc.pictures:
                try:
                    img = picture.get_image(self.doc)
                except Exception:
                    img = None
                h = hashlib.md5(img.tobytes()).hexdigest() if img else None
                self._figures.append((picture, img, h))
                if h:
                    self.hash_info.setdefault(h, {"n": 0, "file": None})["n"] += 1
        return self._figures

    def page_of(self, picture):
        try:
            return picture.prov[0].page_no
        except Exception:
            return None

    def relative_area(self, picture) -> float:
        try:
            prov = picture.prov[0]
            size = self.doc.pages[prov.page_no].size
            bb = prov.bbox
            return abs((bb.r - bb.l) * (bb.t - bb.b)) / (size.width * size.height)
        except Exception:
            return 1.0

    def bbox_bottom_left(self, item):
        prov = item.prov[0]
        return prov.bbox.to_bottom_left_origin(page_height=self.doc.pages[prov.page_no].size.height)


@register_engine
class DoclingEngine(Engine):
    name = "docling"
    description = "Converts the PDF with Docling (tables, figures, reading order)."
    params = {
        "table_mode": "accurate",          # accurate | fast (TableFormer); accurate reads borderless tables
        "do_cell_matching": True,
        "images_scale": 2.0,
        "num_threads": 8,
        "device": "cpu",
        # Docling's default is 0.05: smaller pictures were never sent to the model and
        # got lost (only "<!-- image -->" left). Used only in images mode "model".
        "picture_area_threshold": 0.003,
        "recover_missing_images": True,    # embedded images Docling did not detect
        "rescue_empty_pages": True,        # almost empty page -> whole page to the image reader
        "rescue_min_chars": 40,
        # page breaks of the export do not match the pages (SWADE EN: 201 for 210):
        # export page by page instead, so the page markers stay right (README.md, "Decisions")
        "per_page_on_mismatch": True,
        "checkpoint_out": False,
        "checkpoint_in": "",
    }

    def load(self, ctx) -> None:
        try:
            from docling_core.types.doc import DoclingDocument
        except ImportError:
            raise ImportError("Docling is not installed in this Python "
                              "(use the venv one: venv\\Scripts\\python.exe)") from None
        if self.p["checkpoint_in"]:
            path = Path(self.p["checkpoint_in"])
            print(f"Reading the Docling checkpoint: {path.name}")
            doc = DoclingDocument.load_from_json(path)
        else:
            doc = self._convert(ctx)
            if self.p["checkpoint_out"] and ctx.output_md:
                from docling_core.types.doc import ImageRefMode
                path = ctx.output_md.with_suffix(".docling.json")
                doc.save_as_json(path, image_mode=ImageRefMode.EMBEDDED)
                print(f"Checkpoint saved: {path}")
        image_dir = ctx.output_md.with_name(ctx.output_md.stem + "_files")
        ctx.intermediate = DoclingState(doc=doc, image_dir=image_dir)

    def _convert(self, ctx):
        from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import (
            PdfPipelineOptions, PictureDescriptionApiOptions, TableFormerMode)
        from docling.document_converter import DocumentConverter, PdfFormatOption

        from ..vision.reader import PROMPT_TRIAGE
        p, ollama = self.p, ctx.services["ollama"]
        opts = PdfPipelineOptions()
        opts.do_ocr = False
        opts.do_table_structure = True
        opts.table_structure_options.mode = (TableFormerMode.ACCURATE if p["table_mode"] == "accurate"
                                             else TableFormerMode.FAST)
        opts.table_structure_options.do_cell_matching = p["do_cell_matching"]
        # only in "model" mode Docling sends every figure to the model; in the other
        # modes the triage is done by the image reader (OCR first). Docling only
        # calls an OpenAI-compatible URL: with another provider for the images the
        # image reader sends every figure itself (README.md, "Decisions")
        from ..llm import provider_for
        opts.do_picture_description = (ctx.services["images"]["mode"] == "model"
                                       and provider_for(ctx.services, "images") == "ollama")
        opts.generate_picture_images = True
        opts.generate_page_images = True
        opts.images_scale = p["images_scale"]
        opts.enable_remote_services = True
        device = AcceleratorDevice.CPU if p["device"] == "cpu" else AcceleratorDevice(p["device"])
        opts.accelerator_options = AcceleratorOptions(num_threads=p["num_threads"], device=device)
        opts.picture_description_options = PictureDescriptionApiOptions(
            url=f"{ollama['url'].rstrip('/')}/v1/chat/completions",
            params=dict(model=ollama["model"], max_tokens=ollama["max_tokens"]),
            prompt=PROMPT_TRIAGE,
            timeout=ollama["timeout"],
            picture_area_threshold=p["picture_area_threshold"],
        )
        converter = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})
        print(f"Converting: {ctx.pdf_path.name} (page offset: {ctx.offset})...")
        if ctx.pages:
            return converter.convert(ctx.pdf_path, page_range=ctx.pages).document
        return converter.convert(ctx.pdf_path).document

    def export(self, ctx):
        from .docling_export import export_markdown
        return export_markdown(ctx, self.p)
