"""Inventory of the PDF images (pdf2md/pdf/images.py) on small synthetic PDFs:
orientation as drawn, soft mask, forms, repeated images, raw JPEG, text."""

import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageOps

from pdf2md.pdf.images import Inventory, orientation
from tests.synthetic_pdf import SyntheticPdf, asymmetric

W, H = 60, 40


def quadrants(img):
    """Colour names of the four corners (tl, tr, bl, br) of an image."""
    img = img.convert("RGB")
    w, h = img.size

    def name(x, y):
        r, g, b = img.getpixel((x, y))
        return "R" if r > 150 and g < 100 else "B" if b > 150 and r < 100 else "G"
    return tuple(name(x, y) for x, y in ((w // 8, h // 8), (w - 1 - w // 8, h // 8),
                                         (w // 8, h - 1 - h // 8), (w - 1 - w // 8, h - 1 - h // 8)))


class TestInventory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)        # registered first: runs after the inventories close
        self.dir = Path(tmp.name)

    def build(self, fill):
        pdf = SyntheticPdf()
        fill(pdf)
        path = self.dir / "t.pdf"
        pdf.save(path)
        inv = Inventory(path)
        self.addCleanup(inv.close)
        return inv

    def test_orientation_as_drawn(self):
        # drawn size 120 x 80 points for the upright cases (80 x 120 when turned)
        cases = {
            "upright": (120, 0, 0, 80, 100, 100),
            "mirror x": (-120, 0, 0, 80, 220, 100),
            "mirror y": (120, 0, 0, -80, 100, 180),
            "turn 90": (0, 120, -80, 0, 180, 100),
            "turn 270": (0, -120, 80, 0, 100, 220),
            "transpose": (0, 120, 80, 0, 100, 100),
        }
        for label, m in cases.items():
            with self.subTest(label):
                holder = {}

                def fill(pdf, m=m):
                    holder["im"] = pdf.image(asymmetric(W, H))
                    pdf.page(400, 400).draw(holder["im"], m)
                inv = self.build(fill)
                (iid, image), = inv.images.items()
                got = inv.pixels(iid)
                box = image.first.box
                render = inv.render(1, box, 2.0)
                self.assertEqual(quadrants(got), quadrants(render), label)
                self.assertEqual(got.size, image.drawn_size())

    def test_tilted_image_is_not_exact(self):
        self.assertFalse(orientation((100, 20, -20, 100, 0, 0))[3])
        self.assertTrue(orientation((100, 0, 0, 100, 0, 0))[3])

    def test_soft_mask_and_stored_pixels(self):
        mask = Image.new("L", (W, H), 0)
        mask.paste(255, (0, 0, W // 2, H))
        inv = self.build(lambda pdf: pdf.page().draw(pdf.image(asymmetric(W, H), mask=mask),
                                                     (60, 0, 0, 40, 10, 10)))
        (iid, image), = inv.images.items()
        inv.read_masks()
        self.assertTrue(image.has_mask)
        px = inv.pixels(iid)
        self.assertEqual(px.mode, "RGBA")
        self.assertEqual(px.getpixel((5, 5))[3], 255)
        self.assertEqual(px.getpixel((W - 5, 5))[3], 0)
        self.assertEqual(px.convert("RGB").getpixel((5, 5)), (220, 0, 0))   # Flate: exact pixels

    def test_form_matrix_and_cm_are_composed(self):
        def fill(pdf):
            im = pdf.image(asymmetric(W, H))
            form = pdf.form([(im, (100, 0, 0, 50, 10, 20))], matrix=(0.5, 0, 0, 0.5, 100, 100))
            pdf.page().draw_form(form, (1, 0, 0, 1, 30, 40))
        inv = self.build(fill)
        (_, image), = inv.images.items()
        self.assertEqual([round(v) for v in image.first.box], [135, 150, 185, 175])

    def test_repeated_image_is_one_record(self):
        def fill(pdf):
            im = pdf.image(asymmetric(W, H))
            for _ in range(3):
                pdf.page().draw(im, (60, 0, 0, 40, 10, 10))
        inv = self.build(fill)
        (_, image), = inv.images.items()
        self.assertEqual(image.pages, [1, 2, 3])
        self.assertEqual(len(image.uses), 3)

    def test_raw_jpeg_bytes(self):
        inv = self.build(lambda pdf: pdf.page().draw(pdf.image(asymmetric(W, H), jpeg=True),
                                                     (60, 0, 0, 40, 10, 10)))
        (iid, image), = inv.images.items()
        self.assertTrue(image.is_jpeg)
        data = inv.raw_data(iid)
        self.assertEqual(Image.open(io.BytesIO(data)).format, "JPEG")
        self.assertEqual(Image.open(io.BytesIO(data)).size, (W, H))

    def test_text_rects(self):
        inv = self.build(lambda pdf: pdf.page().text("Hello world", 50, 300, size=12))
        rects = inv.text_rects(1)
        self.assertEqual(sum(n for _, n in rects), 10)
        (x0, y0, x1, y1), _ = rects[0]
        self.assertTrue(45 <= x0 <= 55 and 295 <= y0 <= 305, rects)

    def test_page_range(self):
        def fill(pdf):
            im = pdf.image(asymmetric(W, H))
            for _ in range(4):
                pdf.page().draw(im, (60, 0, 0, 40, 10, 10))
        pdf = SyntheticPdf()
        fill(pdf)
        pdf.save(self.dir / "r.pdf")
        inv = Inventory(self.dir / "r.pdf", pages=(2, 3))
        self.addCleanup(inv.close)
        self.assertEqual(inv.range, [2, 3])
        # the whole book is listed: an image repeated outside the range still counts
        self.assertEqual(next(iter(inv.images.values())).pages, [1, 2, 3, 4])


class TestMirrorHelper(unittest.TestCase):
    def test_quadrants(self):
        self.assertEqual(quadrants(asymmetric()), ("R", "G", "G", "B"))
        self.assertEqual(quadrants(ImageOps.mirror(asymmetric())), ("G", "R", "B", "G"))


if __name__ == "__main__":
    unittest.main()
