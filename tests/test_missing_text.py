"""warn_missing_text (README.md, "Step rules"): PDF text missing from the Markdown."""

import unittest
from types import SimpleNamespace

from pdf2md.document import Document
from pdf2md.report import Report
from pdf2md.steps.post.warn_missing_text import (WarnMissingText, missing_stretches, uncovered_chars,
                                                 undouble)
from pdf2md.text import compact

GLAIVE = ("Algumas vezes eles agem na defesa de seus companheiros, em\n"
          "outras são mais egoístas. Seja como for,\n"
          "o lugar deles costuma ser no\n"
          "meio da briga.\n")


def run_step(pdf_pages, md, **params):
    ctx = SimpleNamespace(data={"pdf_page_texts": pdf_pages, "repeated_lines": None, "side_tabs": None},
                          report=Report())
    WarnMissingText(**params).run(ctx, Document(md))
    return [e.message for e in ctx.report.entries if e.review]


class TestMissingText(unittest.TestCase):
    def test_glaive_lost_end_is_reported(self):
        md = "`📄 Pág. 1`\n\nAlgumas vezes eles agem na defesa de seus companheiros, em\n"
        out = run_step([GLAIVE], md)
        self.assertEqual(len(out), 1)
        self.assertIn("outras são mais egoístas. Seja como for, o lugar deles", out[0])

    def test_all_present_reports_nothing(self):
        md = "`📄 Pág. 1`\n\n" + GLAIVE.replace("\n", " ") + "\n"
        self.assertEqual(run_step([GLAIVE], md), [])

    def test_short_loss_is_not_reported(self):
        md = "`📄 Pág. 1`\n\n" + GLAIVE.replace("meio da briga.", "").replace("\n", " ") + "\n"
        self.assertEqual(run_step([GLAIVE], md), [])

    def test_table_on_previous_page_counts(self):
        """a table that crosses pages is exported on its first page"""
        md = "`📄 Pág. 1`\n\n" + GLAIVE.replace("\n", " ") + "\n\n`📄 Pág. 2`\n\noutro\n"
        self.assertEqual(run_step(["", GLAIVE], md), [])
        self.assertEqual(len(run_step(["", GLAIVE], md, page_window=0)), 1)

    def test_watermark_never_reported(self):
        wm = "Licenciado para Fulano de Tal 000.000.000-00 fulano@example.com"
        ctx = SimpleNamespace(data={"pdf_page_texts": [wm + "\n" + GLAIVE],
                                    "repeated_lines": [(wm, wm.lower(), 1.0, "watermark")],
                                    "side_tabs": None}, report=Report())
        md = "`📄 Pág. 1`\n\n" + GLAIVE.replace("\n", " ") + "\n"
        WarnMissingText().run(ctx, Document(md))
        self.assertFalse(any("Fulano" in e.message for e in ctx.report.entries))

    def test_markdown_unchanged(self):
        """a warning never re-joins the pages (empty markers in a row stay as they are)"""
        md = "`📄 Pág. 1`\n`📄 Pág. 2`\n\nfim\n"
        doc = Document(md)
        ctx = SimpleNamespace(data={"pdf_page_texts": [GLAIVE, ""], "repeated_lines": None,
                                    "side_tabs": None}, report=Report())
        self.assertEqual(WarnMissingText().run(ctx, doc).text, md)

    def test_text_drawn_twice(self):
        self.assertEqual(undouble("Construção de Construção de".split()), ["Construção", "de"])
        self.assertEqual(undouble(["personagempersonagem"]), ["personagem"])
        near = compact("OFICIAIS NÃO-COMISSIONADOS e mais texto")
        self.assertLess(uncovered_chars(compact("OFICIAIS NÃO-COMISSIONADOSOFICIAIS"), near, 12), 30)

    def test_short_words_found_by_chance_do_not_hide_a_loss(self):
        near = compact("outras coisas, são tantas, mais nada, egoístas sim, seja qual, como for")
        lines = [w.split() for w in GLAIVE.splitlines()]
        found = missing_stretches(lines, near, 12)
        self.assertTrue(any("egoístas." in s for s in found))


if __name__ == "__main__":
    unittest.main()
