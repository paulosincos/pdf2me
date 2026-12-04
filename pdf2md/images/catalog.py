"""The images of one conversion: inventory, pre-triage, the user's decisions
and the file names (README.md, "Step rules", collect_images).

- Names: printed page of the first use + sequence in drawing order among the
  images first drawn on that page (``p047-01``); pages before page 1 get a
  letter (``p000a``, ``p000b``). Stable between conversions and the key of the
  review folder.
- Decisions file ``<output>.image-decisions.json`` (next to the Markdown):
  the user's choices keyed by image id (md5 of the stream), so a reconversion
  reuses them: ``decision`` (keep/discard), ``format``, ``quality``, ``note``.
"""

from __future__ import annotations

import json
from pathlib import Path

from .triage import PARAMS as TRIAGE_PARAMS, pretriage

DECISIONS_SUFFIX = ".image-decisions.json"
MANIFEST_SUFFIX = ".image-manifest.json"
REVIEW_SUFFIX = "_review"


def page_label(pdf_page: int, offset: int) -> str:
    book = pdf_page - offset
    if book > 0:
        return f"p{book:03d}"
    if pdf_page <= 26:
        return f"p000{chr(ord('a') + pdf_page - 1)}"
    return f"pdf{pdf_page:03d}"


def image_names(inv, offset: int) -> dict:
    """{image id: name}: printed page of the first use + drawing order."""
    names, seq = {}, {}
    for pg in inv.page_numbers:
        for iid, use in inv.page_uses.get(pg, []):
            if iid in names:
                continue
            label = page_label(pg, offset)
            seq[label] = seq.get(label, 0) + 1
            names[iid] = f"{label}-{seq[label]:02d}"
    return names


def paths_for(output_md: Path) -> dict:
    output_md = Path(output_md)
    return {
        "decisions": output_md.with_name(output_md.stem + DECISIONS_SUFFIX),
        "manifest": output_md.with_name(output_md.stem + MANIFEST_SUFFIX),
        "review": output_md.with_name(output_md.stem + REVIEW_SUFFIX),
        "images": output_md.with_name(output_md.stem + "_files"),
    }


def load_decisions(path: Path) -> dict:
    path = Path(path)
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get("images", {})


def save_decisions(path: Path, decisions: dict) -> None:
    path = Path(path)
    data = {"version": 1, "images": {k: decisions[k] for k in sorted(decisions)}}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


class ImageSet:
    """Inventory + decisions of the images of one conversion."""

    def __init__(self, inv, offset: int = 0, decisions: dict | None = None, triage_params=None):
        self.inv = inv
        self.offset = offset
        self.names = image_names(inv, offset)
        self.by_name = {v: k for k, v in self.names.items()}
        self.triage = pretriage(inv, **(triage_params or {}))
        self.user = dict(decisions or {})

    def decision(self, iid) -> tuple:
        """(decision, reason, source): the user's choice wins over the pre-triage."""
        d = self.triage[iid]
        u = self.user.get(iid, {})
        if u.get("decision") in ("keep", "discard", "doubt"):
            return u["decision"], d.reason, "user"
        return d.decision, d.reason, "pre-triage"

    def wanted(self, iid) -> bool:
        return self.decision(iid)[0] in ("keep", "doubt")

    def uses_on(self, page) -> list:
        """[(image id, Use)] drawn on the page, in drawing order."""
        return list(self.inv.page_uses.get(page, []))

    def format_of(self, iid, default_format: str, default_quality: int) -> tuple:
        u = self.user.get(iid, {})
        return u.get("format", default_format), int(u.get("quality", default_quality))

    def in_range(self, iid) -> bool:
        """Drawn on a page being converted."""
        pages = set(self.inv.range)
        return any(u.page in pages for u in self.inv.images[iid].uses)

    def counts(self) -> dict:
        """{decision: count} of the images drawn on the pages being converted."""
        out = {}
        for iid in self.inv.images:
            if not self.in_range(iid):
                continue
            d = self.decision(iid)[0]
            out[d] = out.get(d, 0) + 1
        return out


def build(pdf_path, pages, offset, output_md=None, triage_params=None, read_review_folder=True,
          report=None):
    """ImageSet of a conversion: inventory of the page range, the decisions
    file and, when there is one, the review folder (applied and saved)."""
    from ..pdf.images import Inventory
    from .review import apply_review
    inv = Inventory(pdf_path, pages)
    decisions = {}
    paths = paths_for(output_md) if output_md else None
    if paths:
        decisions = load_decisions(paths["decisions"])
    images = ImageSet(inv, offset, decisions, triage_params)
    if paths and read_review_folder and paths["review"].is_dir():
        changed = apply_review(images, paths["review"])
        if changed is not None:
            save_decisions(paths["decisions"], images.user)
            msg = (f"Review folder applied: {paths['review'].name} ({changed} decisions differ from "
                   f"the pre-triage); saved to {paths['decisions'].name}")
            print(msg)
            if report is not None:
                report.add(msg)
    for error in inv.errors:
        print(f"  Warning: {error}")
        if report is not None:
            report.review(f"Image inventory: {error}")
    return images


def triage_params_of(params) -> dict:
    """The pre-triage parameters among the step parameters."""
    return {k: getattr(params, k) for k in TRIAGE_PARAMS if hasattr(params, k)}
