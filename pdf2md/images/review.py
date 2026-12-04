"""Review folder of the images (README.md, "Step rules", collect_images).

``<output>_review/`` next to the Markdown:

- ``keep/``, ``doubt/``, ``discard/<reason>/``: one preview per image, named
  after the image (``p047-01.webp``). The user deletes junk or moves files
  between the folders; **files are never renamed**: the name is the key.
- ``_manifest.csv``: name, id, proposal, reason, size, pages; the ``note``
  column may be filled in by the user.
- ``_sheet_keep_01.jpg`` ...: numbered thumbnails to review in bulk.

Reading it back: a file under ``keep/`` or ``doubt/`` is kept, under
``discard/`` (or deleted) is discarded. Only the images listed in the
manifest are read. A folder that exists is never rewritten.
"""

from __future__ import annotations

import csv
from pathlib import Path

FOLDERS = ("keep", "doubt", "discard")
MANIFEST = "_manifest.csv"


class ReviewFolderExists(Exception):
    pass


def _preview(img, max_side: int):
    img = img.copy()
    img.thumbnail((max_side, max_side))
    if img.mode not in ("RGB", "RGBA"):
        img = img.convert("RGBA" if "A" in img.mode else "RGB")
    return img


def _safe(reason: str) -> str:
    return "".join(ch if ch.isalnum() or ch in " -_" else "_" for ch in reason).strip() or "other"


def write_review(images, folder: Path, only_doubt: bool = False, include_decided: bool = False,
                 max_side: int = 1600, sheet: bool = True) -> dict:
    """Writes the review folder; returns {decision: count}. Raises
    ReviewFolderExists when the folder is already there."""
    folder = Path(folder)
    if folder.exists():
        raise ReviewFolderExists(
            f"the review folder already exists: {folder} (it is applied on the next conversion; "
            "delete it to write a new one)")
    rows, counts, thumbs = [], {}, {"keep": [], "doubt": []}
    for iid, name in sorted(images.names.items(), key=lambda kv: kv[1]):
        if (iid in images.user and not include_decided) or not images.in_range(iid):
            continue
        decision, reason, _ = images.decision(iid)
        if only_doubt and decision != "doubt":
            continue
        image = images.inv.images[iid]
        target = folder / decision
        if decision == "discard":
            target = target / _safe(reason)
        target.mkdir(parents=True, exist_ok=True)
        try:
            img = _preview(images.inv.pixels(iid), max_side)
            img.save(target / f"{name}.webp", "WEBP", quality=85, method=2)
        except Exception as error:                 # noqa: BLE001 - listed, not fatal
            reason = f"{reason}; preview failed: {error}"
            img = None
        if img is not None and decision in thumbs:
            thumbs[decision].append((name, img))
        counts[decision] = counts.get(decision, 0) + 1
        rows.append({"name": name, "id": iid, "proposal": decision, "reason": reason,
                     "width": image.width, "height": image.height,
                     "pages": " ".join(str(p - images.offset) for p in image.pages[:8]),
                     "note": images.user.get(iid, {}).get("note", "")})
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / MANIFEST, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["name", "id", "proposal", "reason", "width", "height",
                                          "pages", "note"], delimiter=";")
        w.writeheader()
        w.writerows(rows)
    if sheet:
        for decision, items in thumbs.items():
            _sheets(folder, decision, items)
    return counts


def _sheets(folder: Path, decision: str, items, cols: int = 6, rows: int = 8, cell: int = 220):
    from PIL import Image, ImageDraw
    per = cols * rows
    for k in range(0, len(items), per):
        chunk = items[k:k + per]
        n_rows = (len(chunk) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * cell, n_rows * (cell + 18)), "white")
        draw = ImageDraw.Draw(sheet)
        for j, (name, img) in enumerate(chunk):
            t = img.copy()
            t.thumbnail((cell - 8, cell - 8))
            x, y = (j % cols) * cell, (j // cols) * (cell + 18)
            if t.mode == "RGBA":
                bg = Image.new("RGB", t.size, (235, 235, 235))
                bg.paste(t, mask=t.getchannel("A"))
                t = bg
            sheet.paste(t.convert("RGB"), (x + (cell - t.width) // 2, y + 4))
            draw.text((x + 4, y + cell), name, fill="black")
        sheet.save(folder / f"_sheet_{decision}_{k // per + 1:02d}.jpg", quality=85)


def read_review(folder: Path) -> dict | None:
    """{name: (decision, note)} of the images listed in the manifest, or None
    when the folder has no manifest."""
    folder = Path(folder)
    manifest = folder / MANIFEST
    if not manifest.is_file():
        return None
    where = {}
    for top in FOLDERS:
        base = folder / top
        if base.is_dir():
            for f in base.rglob("*"):
                if f.is_file():
                    where[f.stem] = top
    out = {}
    with open(manifest, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f, delimiter=";"):
            name = row["name"]
            decision = where.get(name, "discard")       # deleted = discarded
            out[name] = (decision, (row.get("note") or "").strip(), row.get("id", ""))
    return out


def apply_review(images, folder: Path):
    """Moves the review folder into ``images.user``; returns how many
    decisions differ from the pre-triage (None: no manifest)."""
    found = read_review(folder)
    if found is None:
        return None
    changed = 0
    for name, (decision, note, iid) in found.items():
        iid = images.by_name.get(name) if iid not in images.inv.images else iid
        if iid is None:
            continue
        entry = dict(images.user.get(iid, {}))
        entry.update(name=name, decision=decision)
        if note:
            entry["note"] = note
        images.user[iid] = entry
        if decision != images.triage[iid].decision:
            changed += 1
    return changed
