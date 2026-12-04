"""Small synthetic PDFs for the image tests, written byte by byte (no PDF
library needed): JPEG or Flate images, soft masks, forms with a matrix, text.

    pdf = SyntheticPdf()
    im = pdf.image(pil_image, jpeg=True, mask=pil_mask)
    page = pdf.page(400, 600)
    page.draw(im, (a, b, c, d, e, f))            # cm + Do
    form = pdf.form([(im, (100, 0, 0, 50, 0, 0))], matrix=(0.5, 0, 0, 0.5, 10, 10))
    page.draw_form(form, (1, 0, 0, 1, 0, 0))
    page.text("Hello", 72, 500, size=10)
    pdf.save(path)
"""

from __future__ import annotations

import io
import zlib


def _num(v) -> str:
    return f"{v:.4f}".rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


class _Page:
    def __init__(self, pdf, width, height):
        self.pdf, self.width, self.height = pdf, width, height
        self.ops, self.xobjects, self.font = [], {}, False

    def draw(self, image_id, matrix):
        name = f"Im{image_id}"
        self.xobjects[name] = image_id
        self.ops.append(f"q {' '.join(_num(v) for v in matrix)} cm /{name} Do Q")
        return self

    def draw_form(self, form_id, matrix=(1, 0, 0, 1, 0, 0)):
        name = f"Fm{form_id}"
        self.xobjects[name] = form_id
        self.ops.append(f"q {' '.join(_num(v) for v in matrix)} cm /{name} Do Q")
        return self

    def text(self, text, x, y, size=10):
        self.font = True
        safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        self.ops.append(f"BT /F1 {_num(size)} Tf {_num(x)} {_num(y)} Td ({safe}) Tj ET")
        return self

    def rect(self, x, y, w, h, gray=0.5):
        self.ops.append(f"q {_num(gray)} g {_num(x)} {_num(y)} {_num(w)} {_num(h)} re f Q")
        return self


class SyntheticPdf:
    def __init__(self):
        self.objects: list[bytes | None] = []    # index + 1 = object number
        self.pages: list[_Page] = []
        self._font = None

    def _reserve(self) -> int:
        self.objects.append(None)
        return len(self.objects)

    def _set(self, num, data: bytes):
        self.objects[num - 1] = data

    def _stream(self, num, header: str, data: bytes):
        self._set(num, f"<< {header} /Length {len(data)} >>\nstream\n".encode("latin-1")
                  + data + b"\nendstream")

    def image(self, img, jpeg=False, mask=None, quality=90) -> int:
        """Image XObject from a PIL image (RGB or L); ``mask`` = L image used as
        /SMask. Returns the object number."""
        num = self._reserve()
        smask = ""
        if mask is not None:
            m = self._reserve()
            mask = mask.convert("L")
            self._stream(m, f"/Type /XObject /Subtype /Image /Width {mask.width} /Height {mask.height} "
                            "/ColorSpace /DeviceGray /BitsPerComponent 8 /Filter /FlateDecode",
                         zlib.compress(mask.tobytes()))
            smask = f" /SMask {m} 0 R"
        gray = img.mode == "L"
        img = img.convert("L" if gray else "RGB")
        cs = "/DeviceGray" if gray else "/DeviceRGB"
        if jpeg:
            buf = io.BytesIO()
            img.save(buf, "JPEG", quality=quality)
            data, filt = buf.getvalue(), "/DCTDecode"
        else:
            data, filt = zlib.compress(img.tobytes()), "/FlateDecode"
        self._stream(num, f"/Type /XObject /Subtype /Image /Width {img.width} /Height {img.height} "
                          f"/ColorSpace {cs} /BitsPerComponent 8 /Filter {filt}{smask}", data)
        return num

    def form(self, draws, matrix=(1, 0, 0, 1, 0, 0), bbox=(-2000, -2000, 4000, 4000)) -> int:
        """Form XObject drawing ``[(image or form id, cm matrix)]``."""
        num = self._reserve()
        ops, res = [], {}
        for obj, m in draws:
            name = f"X{obj}"
            res[name] = obj
            ops.append(f"q {' '.join(_num(v) for v in m)} cm /{name} Do Q")
        resources = " ".join(f"/{k} {v} 0 R" for k, v in res.items())
        self._stream(num, f"/Type /XObject /Subtype /Form /BBox [{' '.join(_num(v) for v in bbox)}] "
                          f"/Matrix [{' '.join(_num(v) for v in matrix)}] "
                          f"/Resources << /XObject << {resources} >> >>",
                     "\n".join(ops).encode("latin-1"))
        return num

    def page(self, width=400, height=600) -> _Page:
        page = _Page(self, width, height)
        self.pages.append(page)
        return page

    def save(self, path) -> None:
        if any(p.font for p in self.pages) and self._font is None:
            self._font = self._reserve()
            self._set(self._font, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
        pages_num = self._reserve()
        kids = []
        for page in self.pages:
            content = self._reserve()
            self._stream(content, "", "\n".join(page.ops).encode("latin-1"))
            xo = " ".join(f"/{k} {v} 0 R" for k, v in page.xobjects.items())
            font = f"/Font << /F1 {self._font} 0 R >>" if page.font else ""
            num = self._reserve()
            self._set(num, (f"<< /Type /Page /Parent {pages_num} 0 R /MediaBox [0 0 {_num(page.width)} "
                            f"{_num(page.height)}] /Resources << /XObject << {xo} >> {font} >> "
                            f"/Contents {content} 0 R >>").encode("latin-1"))
            kids.append(num)
        self._set(pages_num, (f"<< /Type /Pages /Kids [{' '.join(f'{k} 0 R' for k in kids)}] "
                              f"/Count {len(kids)} >>").encode("latin-1"))
        catalog = self._reserve()
        self._set(catalog, f"<< /Type /Catalog /Pages {pages_num} 0 R >>".encode("latin-1"))
        out = io.BytesIO()
        out.write(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n")
        offsets = []
        for k, data in enumerate(self.objects, 1):
            offsets.append(out.tell())
            out.write(f"{k} 0 obj\n".encode("latin-1") + data + b"\nendobj\n")
        xref = out.tell()
        out.write(f"xref\n0 {len(self.objects) + 1}\n0000000000 65535 f \n".encode("latin-1"))
        for off in offsets:
            out.write(f"{off:010d} 00000 n \n".encode("latin-1"))
        out.write(f"trailer\n<< /Size {len(self.objects) + 1} /Root {catalog} 0 R >>\n"
                  f"startxref\n{xref}\n%%EOF\n".encode("latin-1"))
        with open(path, "wb") as f:
            f.write(out.getvalue())


def asymmetric(width=60, height=40, mode="RGB"):
    """Test picture whose orientation can be told apart: red top-left quarter,
    blue bottom-right quarter, green elsewhere."""
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (width, height), (0, 160, 0))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, width // 2 - 1, height // 2 - 1), fill=(220, 0, 0))
    d.rectangle((width // 2, height // 2, width - 1, height - 1), fill=(0, 0, 220))
    return img.convert(mode)
