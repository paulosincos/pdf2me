"""Image files of the output: format strategies (README.md, "Step rules",
collect_images).

- ``webp`` (default): WebP with loss, quality ``webp_quality`` (92), alpha
  without loss; one extension for everything.
- ``preserve``: no new loss. A JPEG with no mask drawn as stored keeps its
  original bytes (``.jpg``); mirrored or turned, its DCT blocks are moved
  without decoding (jpeglib; checked against the decoded image, WebP lossless
  when it does not match); everything else, renders and crops: WebP lossless.
"""

from __future__ import annotations

import io
import os
import tempfile

FORMATS = ("webp", "preserve")


def _webp_ready(img):
    if img.mode in ("RGB", "RGBA"):
        return img
    return img.convert("RGBA" if "A" in img.mode or img.mode == "P" else "RGB")


def webp_bytes(img, quality: int = 92, lossless: bool = False) -> bytes:
    buf = io.BytesIO()
    img = _webp_ready(img)
    if lossless:
        img.save(buf, "WEBP", lossless=True, quality=100, method=4)
    else:
        img.save(buf, "WEBP", quality=int(quality), alpha_quality=100, method=4)
    return buf.getvalue()


def _jpeg_mode(data: bytes):
    from PIL import Image
    try:
        return Image.open(io.BytesIO(data)).mode
    except Exception:              # noqa: BLE001
        return None


def jpeg_transform(data: bytes, transpose: bool, mirror_x: bool, mirror_y: bool,
                   max_diff: int = 4):
    """JPEG bytes turned/mirrored by moving the DCT blocks (no new loss), or
    None when it cannot be done exactly (jpeglib missing, partial blocks,
    unusual sampling): the result is decoded and compared with the decoded
    original turned by Pillow."""
    try:
        import jpeglib
        import numpy as np
    except ImportError:
        return None
    from PIL import Image

    from ..pdf.images import apply_orientation
    tmp = tempfile.mkdtemp(prefix="pdf2md_jpeg_")
    src, dst = os.path.join(tmp, "in.jpg"), os.path.join(tmp, "out.jpg")
    try:
        with open(src, "wb") as f:
            f.write(data)
        jpg = jpeglib.read_dct(src)
        names = [c for c in ("Y", "Cb", "Cr") if getattr(jpg, c, None) is not None]
        arrays = {c: getattr(jpg, c) for c in names}
        qt = jpg.qt
        sign = np.array([(-1) ** u for u in range(8)])
        if transpose:
            arrays = {c: a.transpose(1, 0, 3, 2) for c, a in arrays.items()}
            qt = qt.transpose(0, 2, 1)
        if mirror_x:
            arrays = {c: a[:, ::-1, :, :] * sign[None, None, None, :] for c, a in arrays.items()}
        if mirror_y:
            arrays = {c: a[::-1, :, :, :] * sign[None, None, :, None] for c, a in arrays.items()}
        arrays = {c: np.ascontiguousarray(a) for c, a in arrays.items()}
        if transpose:
            out = jpeglib.from_dct(qt=np.ascontiguousarray(qt), quant_tbl_no=jpg.quant_tbl_no, **arrays)
        else:
            out = jpg
            for c, a in arrays.items():
                setattr(out, c, a)
        out.write_dct(dst)
        with open(dst, "rb") as f:
            result = f.read()
        want = np.asarray(apply_orientation(Image.open(io.BytesIO(data)).convert("RGB"),
                                            transpose, mirror_x, mirror_y)).astype(int)
        got = np.asarray(Image.open(io.BytesIO(result)).convert("RGB")).astype(int)
        if got.shape != want.shape or np.abs(got - want).max() > max_diff:
            return None
        return result
    except Exception:              # noqa: BLE001 - any failure: WebP lossless instead
        return None
    finally:
        for name in (src, dst):
            try:
                os.remove(name)
            except OSError:
                pass
        try:
            os.rmdir(tmp)
        except OSError:
            pass


def encode_original(inv, iid, fmt: str = "webp", quality: int = 92):
    """(bytes, extension, rule) of an embedded image as drawn."""
    from ..pdf.images import orientation
    if fmt not in FORMATS:
        raise ValueError(f"unknown image format {fmt!r} (use {', '.join(FORMATS)})")
    image = inv.images[iid]
    if fmt == "preserve" and image.is_jpeg and not image.has_mask and not image.stencil:
        data = inv.raw_data(iid)
        if _jpeg_mode(data) in ("RGB", "L"):
            t, mx, my, _exact = orientation(image.first.matrix)
            if not (t or mx or my):
                return data, ".jpg", "original JPEG"
            turned = jpeg_transform(data, t, mx, my)
            if turned is not None:
                return turned, ".jpg", "JPEG turned without decoding"
    pixels = inv.pixels(iid)
    if fmt == "preserve":
        return webp_bytes(pixels, lossless=True), ".webp", "WebP lossless"
    return webp_bytes(pixels, quality), ".webp", f"WebP q{int(quality)}"


def encode_pixels(img, fmt: str = "webp", quality: int = 92):
    """(bytes, extension, rule) of a render or crop."""
    if fmt not in FORMATS:
        raise ValueError(f"unknown image format {fmt!r} (use {', '.join(FORMATS)})")
    if fmt == "preserve":
        return webp_bytes(img, lossless=True), ".webp", "WebP lossless"
    return webp_bytes(img, quality), ".webp", f"WebP q{int(quality)}"
