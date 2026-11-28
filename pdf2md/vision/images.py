"""Pixel measurements used to tell illustrations from decoration (PIL)."""

from __future__ import annotations


def uniformity(img) -> float:
    """Share of visible pixels with the median gray (±14). Box shadows and tape
    give ~1.0; real illustrations measured 0.1-0.89."""
    im = img.convert("RGBA")
    im.thumbnail((64, 64))
    data = im.tobytes()
    grays = sorted(int(0.299 * data[k] + 0.587 * data[k + 1] + 0.114 * data[k + 2])
                   for k in range(0, len(data), 4) if data[k + 3] > 200)
    if len(grays) < 30:
        return 1.0
    median = grays[len(grays) // 2]
    return sum(1 for g in grays if abs(g - median) <= 14) / len(grays)


def contrast(img) -> float:
    """Gray standard deviation (transparency over white) of a thumbnail."""
    from PIL import Image, ImageStat
    rgba = img.convert("RGBA")
    rgba.thumbnail((96, 96))
    white = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
    white.alpha_composite(rgba)
    return ImageStat.Stat(white.convert("L")).stddev[0]


def to_png(img):
    """PNG does not take CMYK/YCbCr: convert, keeping transparency if any."""
    if img.mode in ("RGB", "RGBA", "L", "LA", "P"):
        return img
    return img.convert("RGBA" if "A" in img.mode else "RGB")


def signature(img) -> list[float]:
    """24x24 gray vector (transparency over white), centered on its mean."""
    from PIL import Image
    rgba = img.convert("RGBA")
    white = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
    white.alpha_composite(rgba)
    v = list(white.convert("L").resize((24, 24)).tobytes())
    mean = sum(v) / len(v)
    return [x - mean for x in v]


def similarity(a, b) -> float:
    va, vb = signature(a), signature(b)
    num = sum(x * y for x, y in zip(va, vb))
    den = (sum(x * x for x in va) * sum(y * y for y in vb)) ** 0.5 or 1
    return num / den
