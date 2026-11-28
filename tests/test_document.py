import unittest

from pdf2md.document import Document, join_pages, split_pages
from tests.helpers import reference_books


class TestDocument(unittest.TestCase):
    def test_views(self):
        text = "intro\n\n`📄 Pág. 1`\n\n# Title\n\ntext\n\n`📄 Pág. 2`\n\nmore\n"
        doc = Document(text, offset=2)
        self.assertEqual([p.pdf_page for p in doc.pages], [1, 3, 4])
        self.assertEqual(doc.view, "pages")
        doc.pages[2].lines.append("added")
        self.assertIn("added", doc.text)
        self.assertEqual(doc.view, "text")

    def test_join_is_stable_on_reference_books(self):
        """split -> join normalizes once; a second round changes nothing."""
        for md_path, _pdf, offset in reference_books():
            with self.subTest(book=md_path.name):
                once = join_pages(split_pages(md_path.read_text(encoding="utf-8"), offset), offset)
                self.assertEqual(join_pages(split_pages(once, offset), offset), once)
