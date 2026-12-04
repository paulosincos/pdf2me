"""Image files of one conversion and their manifest (README.md, "Step rules",
collect_images).

One file per distinct image, linked as many times as it appears. Names:

- ``p047-01.webp`` (or ``.jpg``): an embedded image, as drawn;
- ``p047-01_labels.webp``: render of its area with the PDF text over it (map
  labels, handout); ``p047-01_page.webp``: the part of a spread drawn on
  the page;
- ``p047-montage-01.webp``: render of a Docling figure made of several images;
- ``p047-crop-01.webp``: Docling crop, when there is no original;
- ``p047-page.webp``: render of a rescued page.

The manifest (``<output>.image-manifest.json``) lists every file with what is
needed to make it again without Docling (images command): kind, image id,
page, box, scale, format.
"""

from __future__ import annotations

import json
import mimetypes
from pathlib import Path

from .catalog import page_label, paths_for
from .encode import encode_original, encode_pixels

MIMETYPES = {".webp": "image/webp", ".jpg": "image/jpeg", ".png": "image/png"}
mimetypes.add_type("image/webp", ".webp")     # Docling checks the type; Windows may not know it


class ImageFiles:
    def __init__(self, images, image_dir: Path, output_md: Path, fmt: str = "webp", quality: int = 92,
                 render_scale: float = 3.0, crop_scale: float = 2.0):
        self.images = images
        self.image_dir = Path(image_dir)
        self.output_md = Path(output_md) if output_md else None
        self.fmt, self.quality = fmt, int(quality)
        self.render_scale, self.crop_scale = float(render_scale), float(crop_scale)
        self.entries: dict[str, dict] = {}       # file name -> manifest entry
        self.by_key: dict[tuple, str] = {}       # (kind, id/hash) -> file name
        self.counters: dict[str, int] = {}
        self.rules: dict[str, int] = {}

    # -- helpers -----------------------------------------------------------------

    def uri(self, file: str) -> str:
        return f"{self.image_dir.name}/{file}"

    def mimetype(self, file: str) -> str:
        return MIMETYPES.get(Path(file).suffix.lower(), "image/webp")

    def _write(self, stem: str, data: bytes, ext: str) -> str:
        self.image_dir.mkdir(parents=True, exist_ok=True)
        file = stem + ext
        (self.image_dir / file).write_bytes(data)
        return file

    def _record(self, file, rule, **entry):
        entry.update(file=file, rule=rule)
        entry.setdefault("linked", True)
        old = self.entries.get(file)
        if old and old.get("linked"):
            entry["linked"] = True
        self.entries[file] = entry
        self.rules[rule] = self.rules.get(rule, 0) + 1

    def _next(self, prefix: str) -> int:
        self.counters[prefix] = self.counters.get(prefix, 0) + 1
        return self.counters[prefix]

    # -- files -------------------------------------------------------------------

    def original(self, iid: str, linked: bool = True) -> str:
        """File of an embedded image (written once)."""
        key = ("original", iid)
        if key in self.by_key:
            file = self.by_key[key]
            if linked:
                self.entries[file]["linked"] = True
            return file
        images = self.images
        fmt, quality = images.format_of(iid, self.fmt, self.quality)
        data, ext, rule = encode_original(images.inv, iid, fmt, quality)
        name = images.names[iid]
        file = self._write(name, data, ext)
        image = images.inv.images[iid]
        decision, reason, source = images.decision(iid)
        self._record(file, rule, kind="original", id=iid, name=name, page=image.first.page,
                     box=[round(v, 2) for v in image.first.box], format=fmt, quality=quality,
                     linked=linked, decision=decision, reason=reason, source=source)
        self.by_key[key] = file
        return file

    def render(self, kind: str, page: int, box, iid: str | None = None, linked: bool = True) -> str:
        """Render of an area of the page: ``labels``/``page`` of an image
        (named after it) or ``montage`` (numbered per page)."""
        key = (kind, iid or (page, tuple(round(v, 1) for v in box)))
        if key in self.by_key:
            return self.by_key[key]
        if iid:
            stem = f"{self.images.names[iid]}_{kind}"
        else:
            label = page_label(page, self.images.offset)
            stem = f"{label}-{kind}-{self._next(label + kind):02d}"
        fmt, quality = (self.images.format_of(iid, self.fmt, self.quality) if iid
                        else (self.fmt, self.quality))
        img = self.images.inv.render(page, box, self.render_scale)
        data, ext, rule = encode_pixels(img, fmt, quality)
        file = self._write(stem, data, ext)
        self._record(file, f"render x{self.render_scale:g}, {rule}", kind=kind, id=iid, page=page,
                     box=[round(v, 2) for v in box], scale=self.render_scale, format=fmt,
                     quality=quality, linked=linked)
        self.by_key[key] = file
        return file

    def crop(self, img, page: int, box, digest: str | None = None, why: str = "") -> str:
        """Crop of a figure with no original: pdfium render of the area at
        ``crop_scale`` (Docling's page images paint some soft-masked images
        over black: Lago Crater section dividers, Savage Worlds p. 16); Docling's
        crop ``img`` only when the render fails. The same crop repeated is one file."""
        key = ("crop", digest) if digest else None
        if key and key in self.by_key:
            return self.by_key[key]
        if page and box:
            try:
                img = self.images.inv.render(page, box, self.crop_scale)
            except Exception:                          # noqa: BLE001 - Docling's crop stays
                pass
        label = page_label(page, self.images.offset) if page else "p000"
        stem = f"{label}-crop-{self._next(label + 'crop'):02d}"
        data, ext, rule = encode_pixels(img, self.fmt, self.quality)
        file = self._write(stem, data, ext)
        self._record(file, f"crop, {rule}", kind="crop", page=page,
                     box=[round(v, 2) for v in box] if box else None, scale=self.crop_scale,
                     format=self.fmt, quality=self.quality, why=why)
        if key:
            self.by_key[key] = file
        return file

    def page_image(self, img, page: int) -> str:
        stem = f"{page_label(page, self.images.offset)}-page"
        data, ext, rule = encode_pixels(img, self.fmt, self.quality)
        file = self._write(stem, data, ext)
        w, h = self.images.inv.page_size.get(page, (0, 0))
        self._record(file, f"page, {rule}", kind="page", page=page, box=[0, 0, w, h],
                     scale=self.crop_scale, format=self.fmt, quality=self.quality)
        return file

    # -- manifest ----------------------------------------------------------------

    def write_manifest(self) -> Path | None:
        if not self.output_md or not self.entries:
            return None
        path = paths_for(self.output_md)["manifest"]
        data = {"version": 1, "pdf": Path(self.images.inv.path).name, "offset": self.images.offset,
                "images_dir": self.image_dir.name, "format": self.fmt, "quality": self.quality,
                "files": [self.entries[k] for k in sorted(self.entries)]}
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        return path
