import unittest
from pathlib import Path

from pdf2md.profile import profile
from tests.helpers import PDFS, golden


class TestProfile(unittest.TestCase):
    def test_golden(self):
        for name in ("Deadlands - Compêndio (SWADE) (+).pdf", "Deadlands - Hell on the High Plains.pdf"):
            pdf = PDFS / name
            if not pdf.is_file():
                continue
            with self.subTest(pdf=name):
                expected = golden("profile", f"{Path(name).stem}.profile.txt").read_text(encoding="utf-8")
                self.assertEqual(profile(pdf) + "\n", expected)
