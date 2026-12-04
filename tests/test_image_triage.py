"""Pre-triage rules (pdf2md/images/triage.py) on feature sets, and the
features measured on a synthetic PDF."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

from pdf2md.images.triage import PARAMS, decide, pretriage
from pdf2md.pdf.images import Inventory
from tests.synthetic_pdf import SyntheticPdf, asymmetric

P = SimpleNamespace(**PARAMS)


def features(**kw):
    base = dict(min_side=400, aspect=1.3, pages=1, contrast=60.0, uniformity=0.4, transparent=0.0,
                covered_later=0.0, page_share=0.3, box_share=0.3, text_opaque=0, text_cover=0.0,
                visible_share=1.0)
    base.update(kw)
    return base


class TestRules(unittest.TestCase):
    def check(self, expected, **kw):
        d = decide(features(**kw), P)
        self.assertEqual((d.decision, d.reason), expected, kw)

    def test_plain_illustration(self):
        self.check(("keep", "illustration"))

    def test_small(self):
        self.check(("discard", "small"), min_side=40)
        self.check(("doubt", "small cut-out"), min_side=80, transparent=0.4)
        self.check(("discard", "small"), min_side=80, transparent=0.4, pages=3)

    def test_off_the_page(self):
        self.check(("discard", "off the page"), visible_share=0.05)

    def test_repeated_band_plain(self):
        self.check(("discard", "repeated"), pages=3)
        self.check(("discard", "band"), aspect=5)
        self.check(("discard", "low contrast"), contrast=10)
        self.check(("discard", "uniform"), uniformity=0.97)

    def test_lower_layer(self):
        self.check(("doubt", "under another image"), covered_later=0.9)
        self.check(("discard", "under another image"), covered_later=0.9, page_share=1.0)

    def test_text_on_the_image(self):
        self.check(("keep", "labels"), text_opaque=120, text_cover=0.05)
        self.check(("discard", "box paper"), text_opaque=500, text_cover=0.3)
        self.check(("keep", "cut-out with text around"), text_opaque=300, text_cover=0.3, transparent=0.5)
        self.check(("discard", "page background"), text_opaque=800, text_cover=0.2, page_share=1.0,
                   box_share=1.05)
        self.check(("keep", "spread"), text_opaque=800, page_share=1.0, box_share=2.6)

    def test_full_page_art_without_text_is_kept(self):
        self.check(("keep", "illustration"), page_share=1.0, box_share=1.01)


class TestMeasuredFeatures(unittest.TestCase):
    def test_text_around_a_cutout_is_not_over_it(self):
        mask = Image.new("L", (200, 200), 0)
        mask.paste(255, (0, 0, 60, 200))             # only the left strip is visible
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        pdf = SyntheticPdf()
        page = pdf.page(400, 600)
        page.draw(pdf.image(asymmetric(200, 200), mask=mask), (200, 0, 0, 200, 100, 200))
        for k in range(8):                           # text over the transparent part
            page.text("words over the empty part", 200, 380 - 20 * k, size=8)
        path = Path(tmp.name) / "c.pdf"
        pdf.save(path)
        inv = Inventory(path)
        self.addCleanup(inv.close)
        (d,) = pretriage(inv).values()
        self.assertGreater(d.features["text_chars"], 100)
        self.assertEqual(d.features["text_opaque"], 0)
        self.assertGreater(d.features["transparent"], 0.5)
        self.assertEqual(d.decision, "keep")


if __name__ == "__main__":
    unittest.main()
