"""warn_out_of_order (PDF2MD.md §5.25), with short made-up text."""

import unittest
from types import SimpleNamespace

from pdf2md.document import Document
from pdf2md.report import Report
from pdf2md.steps.post.warn_out_of_order import WarnOutOfOrder

P1 = "Os viajantes seguiram pela estrada velha durante toda a noite escura até encontrar"
P2 = "um acampamento abandonado perto do rio, com as fogueiras ainda quentes e fumegando."
OTHER = "Esta seção trata de regras de combate montado, que são explicadas no capítulo seis."


def warnings(md, pdf_text):
    ctx = SimpleNamespace(data={"pdf_page_texts": [pdf_text]}, report=Report())
    doc = Document(md)
    out = WarnOutOfOrder().run(ctx, doc)
    assert out.text == Document(md).text          # never changes the Markdown
    return [e.message for e in ctx.report.entries if e.review]


class TestOutOfOrder(unittest.TestCase):
    def test_in_order_says_nothing(self):
        md = f"`📄 Pág. 1`\n\n{P1}\n\n{P2}\n\n{OTHER}\n"
        self.assertEqual(warnings(md, f"{P1}\n{P2}\n{OTHER}"), [])

    def test_sentence_cut_by_other_block(self):
        md = f"`📄 Pág. 1`\n\n{P1}\n\n## Título no meio\n\n{OTHER}\n\n{P2}\n"
        out = warnings(md, f"{P1}\n{P2}\nTítulo no meio\n{OTHER}")
        self.assertEqual(len(out), 1)
        self.assertIn("frase continua em outro lugar", out[0])
        self.assertIn("até encontrar' ⟂ 'um acampamento", out[0])

    def test_pieces_of_one_block_swapped(self):
        """'Pequenino': the end of the block comes before its start in the PDF"""
        md = f"`📄 Pág. 1`\n\n{OTHER}\n\n{P2} {P1}\n"
        out = warnings(md, f"{OTHER}\n{P1}\n{P2}")
        self.assertEqual(len(out), 1)
        self.assertIn("mesmo trecho em ordem trocada", out[0])

    def test_uppercase_start_before_other_block_ignored(self):
        """a block starting in uppercase that comes BEFORE the open sentence: no warning"""
        cap = "Um acampamento abandonado perto do rio, com as fogueiras ainda quentes e fumegando."
        md = f"`📄 Pág. 1`\n\n{cap}\n\n{OTHER}\n\n{P1}\n"
        self.assertEqual(warnings(md, f"{P1}\n{cap}\n{OTHER}"), [])

    def test_box_already_moved_says_nothing(self):
        """after move_boxes: A+B joined, the callout right after; the callout header
        is a title, its body is read without the '> '"""
        box = "> [!note] REGRAS DE ACAMPAMENTO\n> " + OTHER
        md = f"`📄 Pág. 1`\n\n{P1} {P2}\n\n{box}\n"
        self.assertEqual(warnings(md, f"{P1}\nREGRAS DE ACAMPAMENTO\n{OTHER}\n{P2}"), [])

    def test_sentence_cut_by_callout(self):
        box = "> [!note] REGRAS DE ACAMPAMENTO\n> " + OTHER
        md = f"`📄 Pág. 1`\n\n{P1}\n\n{box}\n\n{P2}\n"
        out = warnings(md, f"{P1}\n{P2}\nREGRAS DE ACAMPAMENTO\n{OTHER}")
        self.assertEqual(len(out), 1)
        self.assertIn("até encontrar' ⟂ 'um acampamento", out[0])

    def test_ambiguous_start_ignored(self):
        md = f"`📄 Pág. 1`\n\n{P1}\n\n{OTHER}\n\n{P2}\n"
        self.assertEqual(warnings(md, f"{P2}\n{P1}\n{P2}\n{OTHER}"), [])


if __name__ == "__main__":
    unittest.main()
