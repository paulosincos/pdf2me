"""Post pipeline (engine "markdown") on the 4 reference books must give the
golden output byte for byte (Markdown and report). Golden = v2 prototype
output, kept identical through the migration (2026-11-28)."""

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
                self.assertEqual(report, golden("post", f"{stem}.pos.relatorio.txt").read_text(encoding="utf-8"))
                self.assertEqual(text, golden("post", f"{stem}.pos.md").read_text(encoding="utf-8"))

    def test_disabled_steps(self):
        """Disabling steps = the old v2 flags --sem-marcadores / --manter-repetidos."""
        md_path = REFERENCE / "Deadlands - Compêndio.original.md"
        pdf = PDFS / "Deadlands - Compêndio (SWADE) (+).pdf"
        if not (md_path.is_file() and pdf.is_file()):
            self.skipTest("Compêndio ausente")
        for key, disabled in (("sem_marcadores", ["read_bookmarks"]),
                              ("manter_repetidos", ["remove_repeated_lines", "remove_side_tabs"])):
            with self.subTest(option=key):
                text, report = run_post(md_path, pdf, 2, disabled)
                self.assertEqual(report, golden("options", f"compendio.{key}.relatorio.txt").read_text(encoding="utf-8"))
                self.assertEqual(text, golden("options", f"compendio.{key}.md").read_text(encoding="utf-8"))
