"""Pre-triage of the PDF images: keep, discard or doubt, with the reason."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Decision:
    decision: str      # keep | discard | doubt
    reason: str


def pretriage(inv, min_side_px: int = 120, **_):
    return {iid: Decision("keep" if min(im.width, im.height) >= min_side_px else "discard",
                          "size" if min(im.width, im.height) < min_side_px else "ok")
            for iid, im in inv.images.items()}
