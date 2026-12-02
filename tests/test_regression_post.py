"""Post pipeline (engine "markdown") on the 4 reference books must give the
golden output byte for byte (Markdown and report)."""

import unittest

from pdf2md import config
from pdf2md.context import Context
from pdf2md.pipeline import Pipeline
from tests.helpers import REFERENCE, PDFS, golden, reference_books


def run_post(md_path, pdf, offset, disable=()):
    cfg = config.apply_overrides(config.load("default"), engine="markdown",
                                 engine_params={"path": str(md_path)}, disable=disable)
    ctx = Context(pdf_path=pdf, config=cfg, offset=offset)
    doc = Pipeline(cfg).run(ctx)
    return doc.text, ctx.report.to_text()


class TestRegressionPost(unittest.TestCase):
    def test_reference_books(self):
        for md_path, pdf, offset in reference_books():
            stem = md_path.name[:-3]
            with self.subTest(book=stem):
                text, report = run_post(md_path, pdf, offset)
                self.assertEqual(report, golden("post", f"{stem}.post.report.txt").read_text(encoding="utf-8"))
                self.assertEqual(text, golden("post", f"{stem}.post.md").read_text(encoding="utf-8"))

    def test_disabled_steps(self):
        """Disabling steps: no bookmarks / keep repeated lines."""
        md_path = REFERENCE / "Deadlands - Compêndio.original.md"
        pdf = PDFS / "Deadlands - Compêndio (SWADE) (+).pdf"
        if not (md_path.is_file() and pdf.is_file()):
            self.skipTest("Compêndio missing")
        for key, disabled in (("no_bookmarks", ["read_bookmarks"]),
                              ("keep_repeated", ["remove_repeated_lines", "remove_side_tabs"])):
            with self.subTest(option=key):
                text, report = run_post(md_path, pdf, 2, disabled)
                self.assertEqual(report, golden("options", f"compendium.{key}.report.txt").read_text(encoding="utf-8"))
                self.assertEqual(text, golden("options", f"compendium.{key}.md").read_text(encoding="utf-8"))
