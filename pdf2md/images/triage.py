"""Pre-triage of the PDF images: ``keep``, ``discard`` or ``doubt``, with the
reason (README.md, "Step rules", collect_images).

:func:`measure` computes the features of one image from the inventory;
:func:`decide` applies the rules to the features; :func:`pretriage` does both
for every image. The thresholds are parameters (``PARAMS``), measured on the
hand triage of six books (tools/measure_images.py).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..pdf.images import orientation

#: Thresholds measured on the hand triage of six books (841 images, 450 kept);
#: tools/measure_images.py. Values in the comments: kept x discarded.
PARAMS = {
    "min_side_px": 120,           # smaller: logos, icons, ornaments (17 kept x 137 discarded)...
    "small_doubt_min_side": 60,   # ... but a cut-out of 60-119 px with contrast is a doubt (9 x 9)
    "transparent_share": 0.15,    # transparent pixels of a cut-out figure (183 x 63 above it)
    "min_visible_share": 0.2,     # less of the image on the page: off the page (0 x 10;
                                  # spreads kept show 0.37-0.40)
    "max_repeat_pages": 3,        # drawn on 3+ pages: frame, band, background (0 x 47)
    "max_aspect": 4,              # longer than 4:1: decorative band (0 x 10)
    "min_contrast": 18,           # gray deviation: paper, tape (0 x 141 below it)
    "max_uniformity": 0.95,       # share of the median gray: shadow, tape (0 x 137 above it)
    "covered_share": 0.8,         # covered by images drawn later: lower layer (2 x 45)
    "full_page_share": 0.95,      # visible share of the page: a full-page image
    "spread_box_share": 1.5,      # box >= 1.5 pages: spread or cover in one image (2 x 0)
    "min_text_opaque": 30,        # characters over opaque pixels: text on the image
    "box_paper_text_cover": 0.12, # text runs cover this share of the box: box paper (maps <= 0.07,
                                  # box papers 0.15-0.38); less: labels of a map or handout
}


@dataclass
class Decision:
    decision: str      # keep | discard | doubt
    reason: str
    features: dict = field(default_factory=dict)


def _area(box) -> float:
    return max(0.0, box[2] - box[0]) * max(0.0, box[3] - box[1])


def _clip(box, size):
    return (max(0.0, box[0]), max(0.0, box[1]), min(size[0], box[2]), min(size[1], box[3]))


def _inverse_point(m, x, y):
    """Page point -> (u, v) in the unit square of the image."""
    a, b, c, d, e, f = m
    det = a * d - b * c
    if abs(det) < 1e-9:
        return None
    x, y = x - e, y - f
    return ((d * x - c * y) / det, (-b * x + a * y) / det)


def _covered_by_later(inv, iid, use) -> float:
    """Share of the box covered by the union of images drawn later on the page
    (grid of 20 x 20 samples)."""
    later = [u.box for other, u in inv.page_uses.get(use.page, []) if u.order > use.order and other != iid]
    if not later:
        return 0.0
    x0, y0, x1, y1 = use.box
    n, hit = 20, 0
    for i in range(n):
        for j in range(n):
            x = x0 + (i + 0.5) * (x1 - x0) / n
            y = y0 + (j + 0.5) * (y1 - y0) / n
            if any(b[0] <= x <= b[2] and b[1] <= y <= b[3] for b in later):
                hit += 1
    return hit / (n * n)


def measure(inv, iid, thumb_side: int = 96) -> dict:
    """Features of one image. Pixels are read only when the image is not tiny."""
    from ..vision.images import contrast, uniformity
    image = inv.images[iid]
    use = image.first
    page_w, page_h = inv.page_size[use.page]
    page_area = page_w * page_h
    box_area = _area(use.box)
    visible = _area(_clip(use.box, (page_w, page_h)))
    w, h = image.width, image.height
    f = {
        "width": w, "height": h, "min_side": min(w, h), "aspect": max(w, h) / max(1, min(w, h)),
        "pages": len(image.pages), "uses": len(image.uses),
        "page_share": visible / page_area if page_area else 0,
        "box_share": box_area / page_area if page_area else 0,     # > 1: bleeds off the page
        "visible_share": visible / box_area if box_area else 0,    # part of the image on the page
        "page_aspect_diff": abs(w / h - page_w / page_h) / (page_w / page_h) if h and page_h else 1,
        "has_mask": image.has_mask, "jpeg": image.is_jpeg,
        "tilted": not orientation(use.matrix)[3],
        "covered_later": _covered_by_later(inv, iid, use),
    }
    # text over the box: all of it, its core, and over opaque pixels
    rects = inv.text_rects(use.page)
    in_box = [(r, n) for r, n in rects
              if use.box[0] <= (r[0] + r[2]) / 2 <= use.box[2] and use.box[1] <= (r[1] + r[3]) / 2 <= use.box[3]]
    f["text_chars"] = sum(n for _, n in in_box)
    f["text_runs"] = len(in_box)
    f["text_chars_per_run"] = f["text_chars"] / len(in_box) if in_box else 0
    f["text_cover"] = sum(_area(r) for r, _ in in_box) / visible if visible else 0
    if min(w, h) < 16:
        f.update(contrast=0.0, uniformity=1.0, transparent=0.0, text_opaque=0)
        return f
    try:
        img = inv.stored_pixels(iid)
    except Exception as error:                 # noqa: BLE001 - reported by the caller
        f.update(contrast=0.0, uniformity=1.0, transparent=0.0, text_opaque=0, error=str(error))
        return f
    thumb = img.copy()
    thumb.thumbnail((thumb_side, thumb_side))
    f["contrast"] = contrast(thumb)
    f["uniformity"] = uniformity(thumb)
    alpha = thumb.getchannel("A") if "A" in thumb.mode else None
    if alpha is not None:
        data = alpha.tobytes()
        f["transparent"] = sum(1 for v in data if v < 128) / len(data)
    else:
        f["transparent"] = 0.0
    opaque = 0
    tw, th = thumb.size
    for r, n in in_box:
        uv = _inverse_point(use.matrix, (r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
        if uv is None or not (0 <= uv[0] <= 1 and 0 <= uv[1] <= 1):
            continue
        if alpha is None:
            opaque += n
            continue
        px = min(tw - 1, int(uv[0] * tw))
        py = min(th - 1, int((1 - uv[1]) * th))
        if alpha.getpixel((px, py)) >= 128:
            opaque += n
    f["text_opaque"] = opaque
    return f


def decide(f: dict, p) -> Decision:
    """Rules in order; the first that applies gives the decision and the reason.
    ``labels`` = keep, with text over it (a render of the area is linked);
    ``spread`` = keep, one image over several pages (cover, spread)."""
    plain = f["contrast"] < p.min_contrast or f["uniformity"] >= p.max_uniformity
    cutout = f["transparent"] >= p.transparent_share
    if f["min_side"] < p.min_side_px:
        if (f["min_side"] >= p.small_doubt_min_side and cutout and not plain
                and f["pages"] < p.max_repeat_pages):
            return Decision("doubt", "small cut-out", f)
        return Decision("discard", "small", f)
    if f["visible_share"] < p.min_visible_share:
        return Decision("discard", "off the page", f)
    if f["pages"] >= p.max_repeat_pages:
        return Decision("discard", "repeated", f)
    if f["aspect"] > p.max_aspect:
        return Decision("discard", "band", f)
    if f["contrast"] < p.min_contrast:
        return Decision("discard", "low contrast", f)
    if f["uniformity"] >= p.max_uniformity:
        return Decision("discard", "uniform", f)
    if f["covered_later"] >= p.covered_share:
        if f["page_share"] >= p.full_page_share:
            return Decision("discard", "under another image", f)
        return Decision("doubt", "under another image", f)
    if f["text_opaque"] >= p.min_text_opaque:
        if f["box_share"] >= p.spread_box_share:
            return Decision("keep", "spread", f)
        if f["page_share"] >= p.full_page_share:
            return Decision("discard", "page background", f)
        if f["text_cover"] >= p.box_paper_text_cover:
            if cutout:
                return Decision("keep", "cut-out with text around", f)
            return Decision("discard", "box paper", f)
        return Decision("keep", "labels", f)
    if f["box_share"] >= p.spread_box_share:
        return Decision("keep", "spread", f)
    return Decision("keep", "illustration", f)


def pretriage(inv, **params):
    from types import SimpleNamespace
    unknown = set(params) - set(PARAMS)
    if unknown:
        raise ValueError(f"unknown pre-triage parameter(s): {sorted(unknown)}")
    p = SimpleNamespace(**{**PARAMS, **params})
    inv.read_masks()
    out = {}
    for iid in inv.images:
        f = measure(inv, iid) if min(inv.images[iid].width, inv.images[iid].height) >= 16 else \
            measure(inv, iid)
        out[iid] = decide(f, p)
    return out
