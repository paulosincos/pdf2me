"""Image files, names, review folder and placement (pdf2md/images/,
engines/docling_export.anchor_for) on synthetic PDFs."""

import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw

from pdf2md.engines.docling_export import anchor_for
from pdf2md.images.catalog import ImageSet, image_names, page_label, paths_for
from pdf2md.images.command import _relink, _without_links
from pdf2md.images.encode import encode_original, jpeg_transform
from pdf2md.images.files import ImageFiles
from pdf2md.images.review import ReviewFolderExists, apply_review, read_review, write_review
from pdf2md.pdf.images import Inventory
from tests.synthetic_pdf import SyntheticPdf, asymmetric


def picture(w=64, h=48):
    img = asymmetric(w, h)
    ImageDraw.Draw(img).line((0, 0, w - 1, h - 1), fill=(255, 255, 0), width=3)
    return img


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def inventory(self, fill, name="t.pdf"):
        pdf = SyntheticPdf()
        fill(pdf)
        path = self.dir / name
        pdf.save(path)
        inv = Inventory(path)
        self.addCleanup(inv.close)
        return inv


class TestEncode(Base):
    def test_webp_default_and_preserve_jpeg(self):
        inv = self.inventory(lambda pdf: pdf.page().draw(pdf.image(picture(), jpeg=True), (64, 0, 0, 48, 10, 10)))
        (iid,) = inv.images
        inv.read_masks()
        data, ext, rule = encode_original(inv, iid, "webp", 92)
        self.assertEqual((ext, Image.open(io.BytesIO(data)).format), (".webp", "WEBP"))
        data, ext, rule = encode_original(inv, iid, "preserve")
        self.assertEqual((ext, rule), (".jpg", "original JPEG"))
        self.assertEqual(data, inv.raw_data(iid))

    def test_preserve_mirrored_jpeg_is_turned_without_decoding(self):
        inv = self.inventory(lambda pdf: pdf.page().draw(pdf.image(picture(), jpeg=True),
                                                         (-64, 0, 0, 48, 80, 10)))
        (iid,) = inv.images
        inv.read_masks()
        data, ext, rule = encode_original(inv, iid, "preserve")
        self.assertEqual((ext, rule), (".jpg", "JPEG turned without decoding"))
        got = Image.open(io.BytesIO(data)).convert("RGB")
        want = inv.pixels(iid).convert("RGB")
        self.assertEqual(got.size, want.size)
        diff = max(abs(a - b) for a, b in zip(got.tobytes(), want.tobytes()))
        self.assertLessEqual(diff, 4)

    def test_partial_blocks_fall_back(self):
        img = picture(61, 45)                   # not a multiple of the JPEG block
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=90)
        self.assertIsNone(jpeg_transform(buf.getvalue(), False, True, False))

    def test_preserve_masked_image_is_lossless_webp(self):
        mask = Image.new("L", (64, 48), 255)
        mask.paste(0, (0, 0, 10, 48))
        inv = self.inventory(lambda pdf: pdf.page().draw(pdf.image(picture(), jpeg=True, mask=mask),
                                                         (64, 0, 0, 48, 10, 10)))
        (iid,) = inv.images
        inv.read_masks()
        data, ext, rule = encode_original(inv, iid, "preserve")
        self.assertEqual((ext, rule), (".webp", "WebP lossless"))
        out = Image.open(io.BytesIO(data))
        self.assertEqual(out.mode, "RGBA")
        want = inv.pixels(iid).convert("RGBA")
        a, b = out.tobytes(), want.tobytes()
        visible = [(a[k:k + 4], b[k:k + 4]) for k in range(0, len(a), 4) if b[k + 3] > 0]
        self.assertTrue(visible)
        self.assertTrue(all(x == y for x, y in visible))     # transparent pixels may lose their colour


class TestNamesAndFiles(Base):
    def test_names_by_printed_page(self):
        self.assertEqual(page_label(5, 2), "p003")
        self.assertEqual(page_label(1, 2), "p000a")
        self.assertEqual(page_label(2, 2), "p000b")

        def fill(pdf):
            a, b = pdf.image(picture()), pdf.image(picture(40, 40))
            pdf.page().draw(a, (64, 0, 0, 48, 10, 10)).draw(b, (40, 0, 0, 40, 100, 10))
            pdf.page().draw(a, (64, 0, 0, 48, 10, 10))
        inv = self.inventory(fill)
        names = sorted(image_names(inv, 0).values())
        self.assertEqual(names, ["p001-01", "p001-02"])

    def test_one_file_per_image_and_manifest(self):
        def fill(pdf):
            a = pdf.image(picture(200, 150))
            pdf.page().draw(a, (200, 0, 0, 150, 10, 10))
            pdf.page().draw(a, (200, 0, 0, 150, 10, 10))
        inv = self.inventory(fill)
        images = ImageSet(inv, 0)
        out = self.dir / "book.md"
        files = ImageFiles(images, self.dir / "book_files", out)
        (iid,) = inv.images
        self.assertEqual(files.original(iid), files.original(iid))
        files.render("labels", 1, (10, 10, 210, 160), iid)
        files.write_manifest()
        manifest = json.loads(paths_for(out)["manifest"].read_text(encoding="utf-8"))
        kinds = sorted(e["kind"] for e in manifest["files"])
        self.assertEqual(kinds, ["labels", "original"])
        self.assertEqual(sorted(p.name for p in (self.dir / "book_files").iterdir()),
                         ["p001-01.webp", "p001-01_labels.webp"])


class TestReviewFolder(Base):
    def setUp(self):
        super().setUp()

        def fill(pdf):
            page = pdf.page()
            page.draw(pdf.image(picture(300, 200)), (300, 0, 0, 200, 10, 10))
            page.draw(pdf.image(picture(320, 200)), (300, 0, 0, 200, 10, 300))
            page.draw(pdf.image(Image.new("RGB", (30, 30), "white")), (30, 0, 0, 30, 350, 500))
        self.inv = self.inventory(fill)
        self.images = ImageSet(self.inv, 0)
        self.folder = self.dir / "book_review"

    def test_unchanged_folder_gives_the_pre_triage(self):
        write_review(self.images, self.folder)
        before = {iid: self.images.decision(iid)[0] for iid in self.inv.images}
        self.assertEqual(apply_review(self.images, self.folder), 0)
        self.assertEqual({iid: self.images.decision(iid)[0] for iid in self.inv.images}, before)

    def test_moved_and_deleted_files(self):
        write_review(self.images, self.folder)
        kept = sorted((self.folder / "keep").iterdir())
        self.assertEqual(len(kept), 2)
        kept[0].unlink()                                         # deleted = discarded
        small = next((self.folder / "discard").rglob("*.webp"))
        small.rename(self.folder / "keep" / small.name)          # moved = kept
        self.assertEqual(apply_review(self.images, self.folder), 2)
        decisions = {self.images.names[iid]: self.images.decision(iid)[0] for iid in self.inv.images}
        self.assertEqual(decisions[kept[0].stem], "discard")
        self.assertEqual(decisions[small.stem], "keep")
        self.assertEqual(read_review(self.folder)[small.stem][0], "keep")

    def test_existing_folder_is_never_rewritten(self):
        write_review(self.images, self.folder)
        with self.assertRaises(ReviewFolderExists):
            write_review(self.images, self.folder)


class TestAnchor(unittest.TestCase):
    def item(self, text):
        return SimpleNamespace(text=text)

    def test_after_nearest_text_above_in_the_column(self):
        a, b, c = self.item("First."), self.item("Second."), self.item("Right column.")
        items = [(0, a, (50, 500, 250, 550)), (1, b, (50, 300, 250, 350)), (2, c, (300, 500, 500, 550))]
        self.assertIs(anchor_for(items, (50, 100, 250, 280))[0], b)
        self.assertIs(anchor_for(items, (300, 100, 500, 480))[0], c)

    def test_continuing_paragraph_is_passed(self):
        a, b = self.item("A paragraph that goes on in the next"), self.item("column and ends here.")
        items = [(0, a, (50, 300, 250, 350)), (1, b, (300, 500, 500, 550))]
        self.assertIs(anchor_for(items, (50, 100, 250, 280))[0], b)

    def test_top_of_column_and_page(self):
        a, b = self.item("Left."), self.item("Right.")
        items = [(0, a, (50, 300, 250, 350)), (1, b, (300, 300, 500, 350))]
        self.assertIs(anchor_for(items, (300, 400, 500, 550))[0], a)        # top of the right column
        self.assertEqual(anchor_for(items, (50, 400, 250, 550)), (None, "page top"))


class TestExtractCommand(Base):
    def test_format_change_relinks_only_the_images(self):
        from pdf2md.images.command import extract
        inv = self.inventory(lambda pdf: pdf.page().draw(pdf.image(picture(), jpeg=True),
                                                         (64, 0, 0, 48, 10, 10)), "book.pdf")
        out = self.dir / "book.md"
        files = ImageFiles(ImageSet(inv, 0), self.dir / "book_files", out)
        file = files.original(next(iter(inv.images)))
        files.write_manifest()
        text = f"Some text.\n\n![Image](book_files/{file})\n\nMore text.\n"
        out.write_text(text, encoding="utf-8")
        inv.close()
        self.assertEqual(extract(self.dir / "book.pdf", out, fmt="preserve"), 0)
        new = out.read_text(encoding="utf-8")
        self.assertEqual(new, text.replace(".webp", ".jpg"))
        self.assertTrue((self.dir / "book_files" / "p001-01.jpg").is_file())
        self.assertFalse((self.dir / "book_files" / "p001-01.webp").exists())
        self.assertEqual((self.dir / "book.md.bak").read_text(encoding="utf-8"), text)
        self.assertEqual(extract(self.dir / "book.pdf", out, only=["nope"]), 2)


class TestRelink(unittest.TestCase):
    def test_only_links_change(self):
        md = "Text (x_files/p001-01.webp).\n\n![Image](x_files/p001-01.webp)\n\n![I](x_files/p002-01.webp)"
        new, n = _relink(md, {"p001-01.webp": "p001-01.jpg"}, "x_files")
        self.assertEqual(n, 1)
        self.assertIn("![Image](x_files/p001-01.jpg)", new)
        self.assertIn("Text (x_files/p001-01.webp).", new)
        self.assertEqual(_without_links(new), _without_links(md))


if __name__ == "__main__":
    unittest.main()
