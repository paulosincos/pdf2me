"""Inventory of the images embedded in a PDF (pypdfium2 + pypdf).

One :class:`PdfImage` per distinct image stream (id = md5 of the raw stream
bytes, the same in both libraries), with every place it is drawn
(:class:`Use`: page, box, matrix, drawing order). Forms are read recursively.

Pixels (:meth:`Inventory.pixels`) are the stored ones, never resampled:
pdfium decodes them (colour space converted) and the alpha comes from the
image's ``/SMask``, read with pypdf (pdfium does not give it without
resampling). The orientation of the first use is applied by exact
transposition (mirror, 90 degree turns). Coordinates: PDF points, origin at the
bottom left of the page (mediabox). README.md, "Step rules".
"""

from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass, field

Box = tuple  # (x0, y0, x1, y1)

IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)


def compose(m, n):
    """Matrix ``m`` followed by ``n`` (PDF row-vector convention)."""
    a, b, c, d, e, f = m
    A, B, C, D, E, F = n
    return (a * A + b * C, a * B + b * D, c * A + d * C, c * B + d * D,
            e * A + f * C + E, e * B + f * D + F)


def matrix_box(m) -> Box:
    a, b, c, d, e, f = m
    xs = [a * u + c * v + e for u, v in ((0, 0), (1, 0), (0, 1), (1, 1))]
    ys = [b * u + d * v + f for u, v in ((0, 0), (1, 0), (0, 1), (1, 1))]
    return (min(xs), min(ys), max(xs), max(ys))


def orientation(m, tolerance: float = 0.01):
    """(transpose, mirror_x, mirror_y, exact) of the drawing matrix. The stored
    row 0 is the top of the image (unit square v = 1). ``exact`` is False when
    the image is turned by an angle that is not a multiple of 90 degrees."""
    a, b, c, d = m[:4]
    if abs(b) > abs(a) and abs(c) > abs(d):          # image x runs along page y
        # page x = c*v (v = 1 - row/height), page y = b*u (u = column/width);
        # after the transposition, columns follow the rows: reversed when c > 0,
        # rows follow the columns: reversed when b > 0
        exact = abs(a) <= tolerance * abs(b) and abs(d) <= tolerance * abs(c)
        return True, c > 0, b > 0, exact
    exact = abs(b) <= tolerance * max(abs(a), 1e-9) and abs(c) <= tolerance * max(abs(d), 1e-9)
    return False, a < 0, d < 0, exact


def apply_orientation(img, transpose, mirror_x, mirror_y):
    from PIL import Image, ImageOps
    if transpose:
        img = img.transpose(Image.Transpose.TRANSPOSE)
    if mirror_x:
        img = ImageOps.mirror(img)
    if mirror_y:
        img = ImageOps.flip(img)
    return img


@dataclass
class Use:
    page: int                  # PDF page, 1-based
    box: Box                   # page points, origin at the bottom left
    matrix: tuple              # page space
    order: int                 # drawing order among the images of the page


@dataclass
class PdfImage:
    id: str                    # md5 of the raw stream bytes
    width: int                 # stored pixels
    height: int
    filters: tuple
    uses: list = field(default_factory=list)
    has_mask: bool = False     # /SMask (soft mask) in the image dictionary
    stencil: bool = False      # /Mask (stencil or colour key): not applied
    raw_size: int = 0

    @property
    def first(self) -> Use:
        return self.uses[0]

    @property
    def pages(self) -> list:
        return sorted({u.page for u in self.uses})

    @property
    def is_jpeg(self) -> bool:
        return self.filters == ("DCTDecode",)

    def drawn_size(self) -> tuple:
        """Pixel size as drawn (sides swapped when turned 90 degrees)."""
        t = orientation(self.first.matrix)[0]
        return (self.height, self.width) if t else (self.width, self.height)


class Inventory:
    """Images of a PDF. The whole document is always listed (under 1 s per
    book), so repeated images and names do not depend on the page range;
    ``range`` holds the pages being converted. Keeps the pdfium document open."""

    def __init__(self, path, pages=None, max_depth: int = 15):
        import pypdfium2 as pdfium
        import pypdfium2.raw as raw
        self.path = str(path)
        self.pdf = pdfium.PdfDocument(self.path)
        n = len(self.pdf)
        first, last = pages or (1, n)
        self.page_numbers = list(range(1, n + 1))
        self.range = list(range(max(1, first), min(n, last) + 1))
        self.images: dict[str, PdfImage] = {}
        self.page_uses: dict[int, list] = {}           # page -> [(image id, Use)] in drawing order
        self.page_size: dict[int, tuple] = {}
        self.origin: dict[int, tuple] = {}
        self.errors: list[str] = []
        self._objects: dict[str, tuple] = {}           # id -> (page, object index path) to decode
        self._pypdf = None
        self._masks = None
        for pg in self.page_numbers:
            try:
                self._read_page(pg, raw, max_depth)
            except Exception as error:                 # noqa: BLE001 - reported, not fatal
                self.errors.append(f"page {pg}: could not list the images ({error})")

    # -- listing ---------------------------------------------------------------

    def _read_page(self, pg, raw, max_depth):
        page = self.pdf[pg - 1]
        x0, y0, x1, y1 = page.get_mediabox()
        self.page_size[pg] = (x1 - x0, y1 - y0)
        self.origin[pg] = (x0, y0)
        uses = self.page_uses.setdefault(pg, [])
        stack = []                                     # (level, page-space matrix of the form)
        for k, obj in enumerate(page.get_objects(max_depth=max_depth)):
            while stack and stack[-1][0] >= obj.level:
                stack.pop()
            parent = stack[-1][1] if stack else IDENTITY
            if obj.type == raw.FPDF_PAGEOBJ_FORM:
                stack.append((obj.level, compose(tuple(obj.get_matrix().get()), parent)))
                continue
            if obj.type != raw.FPDF_PAGEOBJ_IMAGE:
                continue
            try:
                data = bytes(obj.get_data(decode_simple=False))
                w, h = obj.get_px_size()
            except Exception as error:                 # noqa: BLE001
                self.errors.append(f"page {pg}: unreadable image object ({error})")
                continue
            if not data or w <= 0 or h <= 0:
                continue
            m = compose(tuple(obj.get_matrix().get()), parent)
            m = (m[0], m[1], m[2], m[3], m[4] - x0, m[5] - y0)
            iid = hashlib.md5(data).hexdigest()
            image = self.images.get(iid)
            if image is None:
                image = PdfImage(iid, int(w), int(h), tuple(obj.get_filters()), raw_size=len(data))
                self.images[iid] = image
                self._objects[iid] = (pg, k)
            use = Use(pg, matrix_box(m), m, len(uses))
            image.uses.append(use)
            uses.append((iid, use))

    # -- masks (pypdf) ---------------------------------------------------------

    def _mask_index(self):
        """{image id: /SMask object} of every image XObject with a soft mask,
        and the ids with a /Mask; pypdf, without decoding."""
        if self._masks is not None:
            return self._masks
        from pypdf import PdfReader
        self._pypdf = PdfReader(self.path)
        masks, stencils, seen = {}, set(), set()

        def walk(resources, depth):
            try:
                xobjects = resources.get("/XObject") if resources else None
                xobjects = xobjects.get_object() if xobjects else None
            except Exception:                          # noqa: BLE001
                return
            if not xobjects:
                return
            for ref in xobjects.values():
                key = getattr(ref, "idnum", None)
                if key is not None:
                    if key in seen:
                        continue
                    seen.add(key)
                try:
                    obj = ref.get_object()
                    sub = obj.get("/Subtype")
                    if sub == "/Form" and depth < 15:
                        walk(obj.get("/Resources"), depth + 1)
                    elif sub == "/Image":
                        iid = hashlib.md5(obj._data).hexdigest()
                        if "/SMask" in obj:
                            masks[iid] = obj["/SMask"]
                        if "/Mask" in obj:
                            stencils.add(iid)
                except Exception:                      # noqa: BLE001
                    continue

        for pg in self.page_numbers:
            try:
                walk(self._pypdf.pages[pg - 1].get("/Resources"), 0)
            except Exception as error:                 # noqa: BLE001
                self.errors.append(f"page {pg}: could not read the masks ({error})")
        for iid, image in self.images.items():
            image.has_mask = iid in masks
            image.stencil = iid in stencils
        self._masks = masks
        return masks

    def read_masks(self) -> None:
        self._mask_index()

    def _mask(self, iid, size):
        ref = self._mask_index().get(iid)
        if ref is None:
            return None
        from PIL import Image
        obj = ref.get_object()
        w, h = int(obj["/Width"]), int(obj["/Height"])
        bits = int(obj.get("/BitsPerComponent", 8))
        data = obj.get_data()                      # DCT/JPX masks stay encoded (a JPEG file)
        filters = obj.get("/Filter")
        filters = [str(f) for f in filters] if isinstance(filters, list) else [str(filters)]
        if any(f in ("/DCTDecode", "/JPXDecode") for f in filters):
            mask = Image.open(io.BytesIO(data)).convert("L")
        elif bits == 8 and len(data) >= w * h:
            mask = Image.frombytes("L", (w, h), data[: w * h])
        elif bits == 1:
            mask = Image.frombytes("1", (w, h), data).convert("L")
        elif bits == 16 and len(data) >= 2 * w * h:
            mask = Image.frombytes("L", (w, h), bytes(data[0: 2 * w * h: 2]))
        else:
            raise ValueError(f"soft mask not supported: {filters}, {bits} bits")
        if obj.get("/Decode") and list(obj["/Decode"])[:2] == [1, 0]:
            from PIL import ImageOps
            mask = ImageOps.invert(mask)
        if mask.size != size:
            mask = mask.resize(size)               # the mask is resized, never the image
        return mask

    # -- pixels ----------------------------------------------------------------

    def _object(self, iid):
        import pypdfium2.raw as raw
        pg, k = self._objects[iid]
        page = self.pdf[pg - 1]
        for j, obj in enumerate(page.get_objects(max_depth=15)):
            if j == k and obj.type == raw.FPDF_PAGEOBJ_IMAGE:
                return obj
        raise LookupError(f"image {iid[:12]} not found again on page {pg}")

    def stored_pixels(self, iid):
        """Stored pixels, colour converted, mask applied, NOT oriented."""
        obj = self._object(iid)
        img = obj.get_bitmap(render=False).to_pil()
        if img.mode not in ("RGB", "RGBA", "L", "LA"):
            img = img.convert("RGB")
        mask = self._mask(iid, img.size)
        if mask is not None:
            img = img.convert("RGB") if img.mode != "L" else img.convert("L")
            img = img.copy()
            img.putalpha(mask)
        return img

    def pixels(self, iid):
        """Pixels as drawn on the first use (mirror/turn applied, no resampling)."""
        img = self.stored_pixels(iid)
        t, mx, my, _ = orientation(self.images[iid].first.matrix)
        return apply_orientation(img, t, mx, my)

    def raw_data(self, iid) -> bytes:
        """Raw stream bytes (a JPEG file when the filter is DCTDecode only)."""
        return bytes(self._object(iid).get_data(decode_simple=False))

    # -- page text (pdfium) ----------------------------------------------------

    def text_rects(self, pg) -> list:
        """[(box, characters)] of the text runs of the page (pdfium text rects,
        roughly one per line segment), spaces not counted."""
        cache = self.__dict__.setdefault("_text", {})
        if pg not in cache:
            out = []
            try:
                tp = self.pdf[pg - 1].get_textpage()
                for i in range(tp.count_rects()):
                    left, bottom, right, top = tp.get_rect(i)
                    text = tp.get_text_bounded(left, bottom, right, top)
                    n = sum(1 for ch in text if not ch.isspace())
                    if n:
                        ox, oy = self.origin.get(pg, (0.0, 0.0))
                        out.append(((left - ox, bottom - oy, right - ox, top - oy), n))
            except Exception as error:                 # noqa: BLE001
                self.errors.append(f"page {pg}: could not read the text ({error})")
            cache[pg] = out
        return cache[pg]

    def render(self, pg, box: Box, scale: float):
        """Render of an area of the page (no annotations, no form fields)."""
        page = self.pdf[pg - 1]
        w, h = self.page_size[pg]
        x0, y0, x1, y1 = max(0, box[0]), max(0, box[1]), min(w, box[2]), min(h, box[3])
        if x1 <= x0 or y1 <= y0:
            raise ValueError(f"page {pg}: empty area {box}")
        bitmap = page.render(scale=scale, crop=(x0, y0, w - x1, h - y1), may_draw_forms=False,
                             draw_annots=False)
        return bitmap.to_pil()

    def close(self):
        try:
            self.pdf.close()
        except Exception:                              # noqa: BLE001
            pass
