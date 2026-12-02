"""A small stand-in for docling_core's DoclingDocument, built from real PDF
pages (embedded images and their boxes, background boxes, text spans), so the
figure/box steps can be compared with the golden outputs without Docling. Only the parts of
the API the code uses are implemented."""

from __future__ import annotations

import sys
import types
from pathlib import Path
from dataclasses import dataclass, field

from pdf2md.pdf.drawing import background_boxes, image_boxes


class ImageRefMode:
    REFERENCED = "referenced"
    EMBEDDED = "embedded"


class ImageRef:
    def __init__(self, mimetype, dpi, size, uri):
        self.mimetype, self.dpi, self.size, self.uri = mimetype, dpi, size, uri


@dataclass
class BBox:
    l: float
    t: float
    r: float
    b: float

    def to_bottom_left_origin(self, page_height):
        return self          # boxes are already stored with the bottom-left origin


@dataclass
class Prov:
    page_no: int
    bbox: BBox


@dataclass
class Size:
    width: float
    height: float


@dataclass
class PageImage:
    pil_image: object


@dataclass
class Page:
    size: Size
    image: PageImage | None = None


@dataclass
class TextItem:
    text: str
    prov: list
    label: str = "text"


@dataclass
class Picture:
    prov: list
    _img: object
    image: object = "original"
    meta: object = None
    annotations: list = field(default_factory=list)
    label: str = "picture"
    text: str = ""

    def get_image(self, doc):
        return self._img


class FakeDocument:
    def __init__(self, pages, items, pictures):
        self.pages, self._items, self.pictures = pages, items, pictures

    def iterate_items(self):
        for item in self._items:
            yield item, 0

    def export_to_markdown(self, image_mode=None, page_break_placeholder="", include_annotations=False):
        blocks = []
        for pg in sorted(self.pages):
            parts = []
            for item in self._items:
                if item.prov[0].page_no != pg:
                    continue
                if isinstance(item, Picture):
                    if item.image is None:
                        parts.append("<!-- image -->")
                    else:
                        # "/" on every OS (the golden outputs were made on Linux)
                        parts.append(f"![Image]({Path(item.image.uri).as_posix()})")
                else:
                    parts.append(("## " if item.label == "section_header" else "") + item.text)
            blocks.append("\n\n".join(parts))
        return page_break_placeholder.join(blocks)


def install():
    """Registers the fake as docling_core.types.doc when docling_core is missing."""
    try:
        import docling_core  # noqa: F401
        return False
    except ImportError:
        pass
    doc_mod = types.ModuleType("docling_core.types.doc")
    doc_mod.ImageRef, doc_mod.ImageRefMode, doc_mod.DoclingDocument = ImageRef, ImageRefMode, FakeDocument
    sys.modules["docling_core"] = types.ModuleType("docling_core")
    sys.modules["docling_core.types"] = types.ModuleType("docling_core.types")
    sys.modules["docling_core.types.doc"] = doc_mod
    return True


def build(reader, page_numbers, scale=2.0):
    """Deterministic fake document: per page, every drawn image becomes a picture
    (the embedded image as the crop) and every background box gets a short title
    item plus a body item inside it; the plain page text becomes body items."""
    pages, items, pictures = {}, [], []
    for pg in page_numbers:
        page = reader.pages[pg - 1]
        w, h = float(page.mediabox.width), float(page.mediabox.height)
        from PIL import Image
        pages[pg] = Page(Size(w, h), PageImage(Image.new("RGB", (int(w), int(h)), "white")))
        text = (page.extract_text() or "").split("\n")
        body = [l for l in text if len(l.strip()) > 20][:6]
        for k, line in enumerate(body):
            items.append(TextItem(line.strip(), [Prov(pg, BBox(5, h - 5 - k, 6, h - 6 - k))]))
        for k, box in enumerate(background_boxes(page)):
            x0, y0, x1, y1 = box
            title = next((l for l in text if 3 < len(l.strip()) < 40), "TÍTULO")
            items.append(TextItem(title.strip(), [Prov(pg, BBox(x0 + 6, y1 - 6, x1 - 6, y1 - 30))],
                                  "section_header" if k % 2 else "text"))
            items.append(TextItem(" ".join(text)[:200], [Prov(pg, BBox(x0 + 6, y1 - 40, x1 - 6, y0 + 6))]))
        boxes = image_boxes(page)
        for k, im in enumerate(page.images):
            try:
                img = im.image
            except Exception:
                continue
            box = boxes[k] if len(boxes) == len(page.images) else (10, 10, 200, 200)
            pic = Picture([Prov(pg, BBox(box[0], box[3], box[2], box[1]))], img)
            pictures.append(pic)
            items.append(pic)
    return FakeDocument(pages, items, pictures)


def install_converter(build_document):
    """Fake ``docling`` package: DocumentConverter().convert(path, page_range)
    returns ``build_document(path, page_range)``. Options are plain objects."""
    if "docling" in sys.modules and not getattr(sys.modules["docling"], "_fake", False):
        return False

    class Options:
        def __init__(self, **kw):
            self.__dict__.update(kw)
            self.table_structure_options = types.SimpleNamespace()

    class Enum:
        ACCURATE, FAST, CPU, PDF = "accurate", "fast", "cpu", "pdf"

        def __init__(self, value):
            self.value = value

    class Result:
        def __init__(self, document):
            self.document = document

    class DocumentConverter:
        def __init__(self, format_options=None):
            self.format_options = format_options

        def convert(self, path, page_range=None):
            return Result(build_document(path, page_range))

    mods = {
        "docling": {"_fake": True},
        "docling.datamodel": {},
        "docling.datamodel.accelerator_options": {"AcceleratorDevice": Enum, "AcceleratorOptions": Options},
        "docling.datamodel.base_models": {"InputFormat": Enum},
        "docling.datamodel.pipeline_options": {"PdfPipelineOptions": Options,
                                               "PictureDescriptionApiOptions": Options,
                                               "TableFormerMode": Enum},
        "docling.document_converter": {"DocumentConverter": DocumentConverter, "PdfFormatOption": Options},
    }
    for name, attrs in mods.items():
        m = types.ModuleType(name)
        for k, v in attrs.items():
            setattr(m, k, v)
        sys.modules[name] = m
    return True


# -- deterministic fake services ------------------------------------------------

def fake_ocr_lines(img):
    """The image width decides what is 'read' (title, long text or nothing)."""
    w, _h = img.size
    if w % 3 == 0:
        return [("CAPÍTULO DE TESTE", 0.99)]
    if w % 3 == 1:
        return [("Texto longo lido pelo OCR dentro de uma imagem qualquer " * 2, 0.95)]
    return []


def fake_model_answer(*_a, **_k):
    return "Agilidade Força Vigor Espírito e Astúcia são atributos de teste aqui."


class FakeOcr:
    def lines(self, img):
        return fake_ocr_lines(img)


class FakeOllama:
    def describe_image(self, img, prompt):
        return fake_model_answer()

    def ask(self, prompt, max_tokens=400):
        return "SIM" if len(prompt) % 2 else "NAO"

    def check_model(self):
        pass


def build_document_from_path(path, page_range):
    from pypdf import PdfReader
    a, b = page_range
    return build(PdfReader(str(path)), list(range(a, b + 1)))


def files_digest(folder):
    import hashlib
    from pathlib import Path
    folder = Path(folder)
    if not folder.is_dir():
        return {}
    return {f.name: hashlib.md5(f.read_bytes()).hexdigest() for f in sorted(folder.iterdir())}


def run_package(pdf, pages, out_dir, offset=2):
    """Runs the whole package pipeline (docling engine) on the fake document.
    Returns (markdown, report entries as text, images digest)."""
    from pathlib import Path

    from pdf2md import config
    from pdf2md.context import Context
    from pdf2md.pipeline import Pipeline
    install()
    install_converter(build_document_from_path)
    out_dir = Path(out_dir)
    suffix = f".p{pages[0]}-{pages[1]}"
    cfg = config.load("default")
    ctx = Context(pdf_path=Path(pdf), config=cfg, offset=offset, output_dir=out_dir, pages=pages,
                  output_md=out_dir / f"{Path(pdf).stem}{suffix}.md")
    ctx._services.update(ocr=FakeOcr(), ollama=FakeOllama())
    doc = Pipeline(cfg).run(ctx)
    return (doc.text, [e.as_text() for e in ctx.report.entries],
            files_digest(out_dir / f"{Path(pdf).stem}{suffix}_files"))


def real_docling_installed() -> bool:
    """Is the real Docling importable? (found without importing it: slow)"""
    import importlib.util
    mod = sys.modules.get("docling")
    if mod is not None:
        return not getattr(mod, "_fake", False)
    return importlib.util.find_spec("docling") is not None


def run_package_isolated(pdf, pages, out_dir, offset=2):
    """run_package in a child process that hides the real Docling (venv on
    Windows: the fake only installs itself when Docling was not imported)."""
    import json
    import subprocess
    from pathlib import Path
    root = Path(__file__).resolve().parent.parent
    result = Path(out_dir) / "fake_result.json"
    cmd = [sys.executable, "-m", "tests.fake_docling", str(pdf), str(pages[0]), str(pages[1]),
           str(offset), str(out_dir), str(result)]
    proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"Docling falso no subprocesso falhou:\n{proc.stderr[-3000:]}")
    data = json.loads(result.read_text(encoding="utf-8"))
    return data["md"], data["report"], data["images"]


if __name__ == "__main__":
    # child of run_package_isolated: hide the real Docling before anything imports it
    import json
    from pathlib import Path
    sys.modules["docling_core"] = None
    pdf_arg, a_arg, b_arg, offset_arg, out_arg, result_arg = sys.argv[1:7]
    md, report, images = run_package(Path(pdf_arg), (int(a_arg), int(b_arg)), out_arg, int(offset_arg))
    Path(result_arg).write_text(json.dumps({"md": md, "report": report, "images": images},
                                           ensure_ascii=False), encoding="utf-8")
