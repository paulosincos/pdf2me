"""Whole conversion with the docling engine on FAKE Docling documents built
from real PDF pages (tests/fake_docling.py), fake OCR and fake model: Markdown
byte for byte, report as a multiset, saved images by name and bytes. Runs
every line of the engine, process and output steps without Docling/Ollama.
Slow (~1 min per case); PDF2MD_FAKE_CASE=0|1|2|3 runs one case. With the real
Docling installed, each case runs in a child process that hides it."""

import json
import re
import tempfile
import unittest
from collections import Counter

from tests import fake_docling
from tests.helpers import FAKE_CASES, PDFS, golden


RE_IMAGE_LINK = re.compile(r"!\[[^\]]*\]\((?:[^()]|\([^()]*\))*\)")


def without_images(md: str) -> list:
    """Text lines with the image links removed: the image work must not
    change the text, only links and their place (README.md, "Tests")."""
    return [line for line in (l.strip() for l in RE_IMAGE_LINK.sub("", md).split("\n")) if line]


class TestRegressionFakeDocling(unittest.TestCase):
    def test_cases(self):
        # with the real Docling installed (venv on Windows), each case runs in a
        # child process that hides it; otherwise in this process
        run = (fake_docling.run_package_isolated if fake_docling.real_docling_installed()
               else fake_docling.run_package)
        for key, name, a, b, offset in FAKE_CASES:
            pdf = PDFS / name
            if not pdf.is_file():
                continue
            with self.subTest(case=key), tempfile.TemporaryDirectory() as tmp:
                md, report, images = run(pdf, (a, b), tmp, offset)
                expected = golden("fake_docling", f"{key}.md").read_text(encoding="utf-8")
                self.assertEqual(without_images(md), without_images(expected), "the TEXT changed")
                self.assertEqual(Counter(report), Counter(json.loads(
                    golden("fake_docling", f"{key}.report.json").read_text(encoding="utf-8"))))
                self.assertEqual(md, expected)
                self.assertEqual(images, json.loads(golden("fake_docling", f"{key}.images.json").read_text()))
