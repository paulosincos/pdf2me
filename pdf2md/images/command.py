"""``pdf2md images``: review folder and images-only re-extraction
(README.md, "Images").

    pdf2md images review BOOK.pdf [-o DIR] [--pages A-B] [--offset N|auto] [--only-doubt] [--all]
    pdf2md images extract BOOK.pdf OUT.md [--only NAME ...] [--image-format F] [--webp-quality Q]
                          [--dry-run]

``review`` writes ``<output>_review/`` (no Docling; seconds); the next
conversion or ``extract`` applies it. ``extract`` redoes the image files of a
conversion from its manifest, without reconverting the text: only the links
whose file name changes are rewritten in the Markdown, which is checked to be
otherwise identical and kept as ``.bak``.
"""

from __future__ import annotations

import json
import re
import shutil
import urllib.parse
from pathlib import Path

from .catalog import build, load_decisions, paths_for, save_decisions
from .encode import FORMATS
from .files import ImageFiles
from .review import ReviewFolderExists, write_review


def output_md_for(pdf: Path, out_dir: Path, pages) -> Path:
    suffix = f".p{pages[0]}-{pages[1]}" if pages else ""
    return out_dir / f"{pdf.stem}{suffix}.md"


def review(pdf: Path, output_md: Path, pages, offset: int, only_doubt: bool, include_decided: bool,
           triage_params=None) -> int:
    images = build(pdf, pages, offset, output_md, triage_params, read_review_folder=False)
    folder = paths_for(output_md)["review"]
    try:
        counts = write_review(images, folder, only_doubt=only_doubt, include_decided=include_decided)
    except ReviewFolderExists as error:
        print(f"Error: {error}")
        return 2
    total = sum(counts.values())
    print(f"Review folder: {folder} ({total} images: "
          + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) + ")")
    print("Delete the junk or move files between keep/, doubt/ and discard/ (never rename them); "
          "the next conversion (or 'pdf2md images extract') applies it.")
    return 0


def _relink(md: str, renames: dict, dir_name: str) -> tuple:
    """Markdown with the links of the renamed files changed; (text, count)."""
    count = 0
    for old, new in renames.items():
        for a, b in ((f"{dir_name}/{old}", f"{dir_name}/{new}"),
                     (urllib.parse.quote(f"{dir_name}/{old}"), urllib.parse.quote(f"{dir_name}/{new}"))):
            pattern = re.compile(r"(!\[[^\]]*\]\()" + re.escape(a) + r"\)")
            md, n = pattern.subn(lambda m, b=b: m.group(1) + b + ")", md)
            count += n
    return md, count


def _without_links(md: str) -> str:
    return re.sub(r"!\[[^\]]*\]\([^)]*\)", "![]()", md)


def extract(pdf: Path, output_md: Path, only=None, fmt=None, quality=None, dry_run=False,
            render_scale=None) -> int:
    paths = paths_for(output_md)
    if not paths["manifest"].is_file():
        print(f"Error: no image manifest next to the Markdown ({paths['manifest'].name}); conversions "
              "made before the manifest existed are not handled (README.md, Roadmap)")
        return 2
    manifest = json.loads(paths["manifest"].read_text(encoding="utf-8"))
    entries = manifest["files"]
    offset = int(manifest.get("offset", 0))
    pages_used = sorted({e["page"] for e in entries if e.get("page")})
    pages = (pages_used[0], pages_used[-1]) if pages_used else None
    images = build(pdf, pages, offset, output_md)
    if fmt and fmt not in FORMATS:
        print(f"Error: unknown image format {fmt!r} (use {', '.join(FORMATS)})")
        return 2
    wanted = set(only or [])
    names = {e.get("name") or Path(e["file"]).stem for e in entries}
    unknown = {w for w in wanted if w not in names and w not in {Path(e["file"]).stem for e in entries}}
    if unknown:
        print(f"Error: not in the manifest: {', '.join(sorted(unknown))}")
        return 2
    # per-image choices go to the decisions file (a reconversion keeps them)
    if wanted and (fmt or quality):
        for e in entries:
            if e.get("id") and (e.get("name") in wanted or Path(e["file"]).stem in wanted):
                entry = images.user.setdefault(e["id"], {"name": e.get("name")})
                if fmt:
                    entry["format"] = fmt
                if quality:
                    entry["quality"] = int(quality)
    default_fmt = manifest.get("format", "webp") if wanted else (fmt or manifest.get("format", "webp"))
    default_q = int(manifest.get("quality", 92)) if wanted else int(quality or manifest.get("quality", 92))
    stage = paths["images"].with_name(paths["images"].name + ".new") if not dry_run else None
    files = ImageFiles(images, stage or paths["images"], output_md, default_fmt, default_q,
                       render_scale or 3.0)
    renames, redone = {}, 0
    for e in entries:
        stem = Path(e["file"]).stem
        if wanted and stem not in wanted and e.get("name") not in wanted:
            continue
        kind = e.get("kind")
        if dry_run:
            print(f"  would redo {e['file']} ({kind})")
            continue
        try:
            if kind == "original":
                new = files.original(e["id"], linked=e.get("linked", True))
            elif kind in ("labels", "page") and e.get("id"):
                new = files.render(kind, e["page"], e["box"], e["id"])
            elif kind == "montage":
                new = files.render("montage", e["page"], e["box"])
            elif kind in ("crop", "page") and e.get("box"):
                img = images.inv.render(e["page"], e["box"], float(e.get("scale") or 2.0))
                data_fmt = (fmt or e.get("format", "webp"), int(quality or e.get("quality", 92)))
                from .encode import encode_pixels
                data, ext, rule = encode_pixels(img, *data_fmt)
                new = stem + ext
                (files.image_dir).mkdir(parents=True, exist_ok=True)
                (files.image_dir / new).write_bytes(data)
                files.entries[new] = {**e, "file": new, "format": data_fmt[0], "quality": data_fmt[1],
                                      "rule": f"{kind} redone, {rule}"}
            else:
                print(f"  skipped {e['file']}: cannot be redone ({kind})")
                continue
        except Exception as error:                 # noqa: BLE001
            print(f"  failed {e['file']}: {error}")
            continue
        redone += 1
        if new != e["file"]:
            renames[e["file"]] = new
    if dry_run:
        return 0
    md_path = Path(output_md)
    md = md_path.read_text(encoding="utf-8") if md_path.is_file() else ""
    new_md, n_links = _relink(md, renames, paths["images"].name)
    if _without_links(new_md) != _without_links(md):
        print("Error: relinking would change text outside the image links; nothing changed")
        shutil.rmtree(stage, ignore_errors=True)
        return 2
    # move the new files in; keep the files not redone
    target = paths["images"]
    target.mkdir(parents=True, exist_ok=True)
    for f in stage.iterdir() if stage.exists() else []:
        shutil.move(str(f), str(target / f.name))
    shutil.rmtree(stage, ignore_errors=True)
    for old, new in renames.items():
        if old != new and (target / old).exists():
            (target / old).unlink()
    # manifest: old entries not redone + new ones
    by_file = {e["file"]: e for e in entries if e["file"] not in renames and e["file"] not in files.entries}
    by_file.update(files.entries)
    manifest["files"] = [by_file[k] for k in sorted(by_file)]
    if not wanted:
        manifest["format"], manifest["quality"] = default_fmt, default_q
    paths["manifest"].write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if images.user != load_decisions(paths["decisions"]):
        save_decisions(paths["decisions"], images.user)
    if n_links:
        shutil.copy2(md_path, md_path.with_suffix(md_path.suffix + ".bak"))
        md_path.write_text(new_md, encoding="utf-8")
    print(f"{redone} image files redone; {len(renames)} renamed, {n_links} links rewritten"
          + (f" (backup: {md_path.name}.bak)" if n_links else ""))
    return 0
