"""Regenerates tests/golden/ from the CURRENT package, after an intentional
change of behavior. Review first what changed (the failing test shows it, and
the .report.jsonl tells which step wrote each line); then:

    python -m tests.update_golden            # everything (~5 min)
    python -m tests.update_golden post profile
    python -m tests.update_golden fake 0     # one fake Docling case

Write in the commit message why the output changed.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from tests.helpers import BOOKS, FAKE_CASES, GOLDEN, PDFS, REFERENCE

LF = chr(10)   # same files on Windows and Linux (write_text would write CRLF on Windows)


def update_post():
    from tests.test_regression_post import run_post
    (GOLDEN / "post").mkdir(parents=True, exist_ok=True)
    for md, pdf, offset in BOOKS:
        if not (REFERENCE / md).is_file() or not (PDFS / pdf).is_file():
            continue
        text, report = run_post(REFERENCE / md, PDFS / pdf, offset)
        stem = md[:-3]
        (GOLDEN / "post" / f"{stem}.post.md").write_text(text, encoding="utf-8", newline=LF)
        (GOLDEN / "post" / f"{stem}.post.report.txt").write_text(report, encoding="utf-8", newline=LF)
        print("post:", stem)
    md, pdf = REFERENCE / "Deadlands - Compêndio.original.md", PDFS / "Deadlands - Compêndio (SWADE) (+).pdf"
    (GOLDEN / "options").mkdir(parents=True, exist_ok=True)
    for key, disabled in (("no_bookmarks", ["read_bookmarks"]),
                          ("keep_repeated", ["remove_repeated_lines", "remove_side_tabs"])):
        text, report = run_post(md, pdf, 2, disabled)
        (GOLDEN / "options" / f"compendium.{key}.md").write_text(text, encoding="utf-8", newline=LF)
        (GOLDEN / "options" / f"compendium.{key}.report.txt").write_text(report, encoding="utf-8", newline=LF)
        print("options:", key)


def update_profile():
    from pdf2md.profile import profile
    (GOLDEN / "profile").mkdir(parents=True, exist_ok=True)
    for name in ("Deadlands - Compêndio (SWADE) (+).pdf", "Deadlands - Hell on the High Plains.pdf"):
        (GOLDEN / "profile" / f"{Path(name).stem}.profile.txt").write_text(profile(PDFS / name) + "\n",
                                                                         encoding="utf-8", newline=LF)
        print("profile:", name)


def update_fake(only=None):
    from tests import fake_docling
    (GOLDEN / "fake_docling").mkdir(parents=True, exist_ok=True)
    for k, (key, name, a, b, offset) in enumerate(FAKE_CASES):
        if only is not None and k != only:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            md, report, images = fake_docling.run_package(PDFS / name, (a, b), tmp, offset)
        (GOLDEN / "fake_docling" / f"{key}.md").write_text(md, encoding="utf-8", newline=LF)
        (GOLDEN / "fake_docling" / f"{key}.report.json").write_text(
            json.dumps(sorted(report), ensure_ascii=False, indent=0), encoding="utf-8", newline=LF)
        (GOLDEN / "fake_docling" / f"{key}.images.json").write_text(json.dumps(images, indent=1),
                                                                    encoding="utf-8", newline=LF)
        print("fake_docling:", key)


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv) or ["post", "profile", "fake"]
    if "post" in args:
        update_post()
    if "profile" in args:
        update_profile()
    if "fake" in args:
        k = args.index("fake")
        update_fake(int(args[k + 1]) if k + 1 < len(args) and args[k + 1].isdigit() else None)


if __name__ == "__main__":
    main()
