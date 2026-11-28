"""Whole conversion with the docling engine on FAKE Docling documents built
from real PDF pages (tests/fake_docling.py), fake OCR and fake model: Markdown
byte for byte, report as a multiset, saved images by name and bytes. Runs
every line of the engine, process and output steps without Docling/Ollama.
Slow (~1 min per case); PDF2MD_FAKE_CASE=0|1|2 runs one case."""

import json
import tempfile
import unittest
from collections import Counter

from tests import fake_docling
from tests.helpers import FAKE_CASES, PDFS, golden


class TestRegressionFakeDocling(unittest.TestCase):
    def test_cases(self):
        try:
            import docling  # noqa: F401
            if not getattr(docling, "_fake", False):
                self.skipTest("Docling real instalado: este teste usa o falso (rode em outro ambiente)")
        except ImportError:
            pass
        for key, name, a, b in FAKE_CASES:
            pdf = PDFS / name
            if not pdf.is_file():
                continue
            with self.subTest(case=key), tempfile.TemporaryDirectory() as tmp:
                md, report, images = fake_docling.run_package(pdf, (a, b), tmp)
                self.assertEqual(Counter(report), Counter(json.loads(
                    golden("fake_docling", f"{key}.relatorio.json").read_text(encoding="utf-8"))))
                self.assertEqual(md, golden("fake_docling", f"{key}.md").read_text(encoding="utf-8"))
                self.assertEqual(images, json.loads(golden("fake_docling", f"{key}.images.json").read_text()))
