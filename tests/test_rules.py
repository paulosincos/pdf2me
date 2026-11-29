"""Fidelity guards, with short made-up text (no book text: runs on a clean
clone). PDF2MD.md §5.2 (fake headings and labels), §5.10 (watermark never in
the report), §5.18 and §5.21 (PDF check before joining)."""

import unittest
from types import SimpleNamespace

from pdf2md.document import Document
from pdf2md.headings import is_fake_heading, is_label
from pdf2md.pdf.text import neighbors_in_pdf
from pdf2md.report import Report
from pdf2md.steps.post.join_split_list_items import JoinSplitListItems
from pdf2md.steps.post.join_split_paragraphs import JoinSplitParagraphs
from pdf2md.steps.post.remove_repeated_lines import RemoveRepeatedLines
from pdf2md.text import compact

A = "Os viajantes seguiram pela estrada velha durante toda a noite até encontrar um grupo de"
B = "bandidos acampados perto do rio, que fugiram ao ver as tochas."
OTHER = "Esta seção trata de outro assunto inteiramente diferente do anterior."


def ctx_with(pdf_text=None, **data):
    return SimpleNamespace(data={"pdf_text": pdf_text, **data}, report=Report())


class TestPdfCheck(unittest.TestCase):
    def test_neighbors(self):
        self.assertTrue(neighbors_in_pdf(compact(A + " " + B), A, B, 20, 250))

    def test_far_apart_refused(self):
        """'Pequenino' (SWADE p. 17): the pieces exist, but not in sequence"""
        pdf = compact(A + " " + OTHER * 6 + " " + B)
        self.assertFalse(neighbors_in_pdf(pdf, A, B, 20, 250))

    def test_not_found_refused(self):
        self.assertFalse(neighbors_in_pdf(compact(OTHER), A, B, 20, 250))


class TestJoinSplitParagraphs(unittest.TestCase):
    def run_step(self, text, pdf):
        ctx = ctx_with(compact(pdf))
        return JoinSplitParagraphs().run(ctx, Document(text)).text, ctx.report

    def test_joins_across_page_marker(self):
        out, _ = self.run_step(f"{A}\n\n`📄 Pág. 2`\n\n{B}\n", A + " " + B)
        self.assertIn(f"{A} {B}", out)
        self.assertLess(out.index(B), out.index("`📄 Pág. 2`"))   # marker goes after the paragraph

    def test_refused_without_pdf_sequence(self):
        out, rep = self.run_step(f"{A}\n\n{B}\n", A + " " + OTHER * 6 + " " + B)
        self.assertNotIn(f"{A} {B}", out)
        self.assertTrue(any("NÃO foram unidos" in e.message for e in rep.entries))

    def test_uppercase_or_closed_not_joined(self):
        for a, b in ((A, "Bandidos " + B), (A + ".", B)):
            with self.subTest(a=a[-10:], b=b[:10]):
                out, _ = self.run_step(f"{a}\n\n{b}\n", a + " " + b)
                self.assertNotIn(f"{a} {b}", out)

    def test_different_boxes_not_joined(self):
        out, _ = self.run_step(f"{A}⟦Q1⟧\n\n{B}\n", A + " " + B)
        self.assertNotIn(f"{A} {B}", out.replace("⟦Q1⟧", ""))


class TestJoinSplitListItems(unittest.TestCase):
    def run_step(self, text, pdf):
        return JoinSplitListItems().run(ctx_with(compact(pdf)), Document(text)).text

    def test_lowercase_continuation(self):
        out = self.run_step("- Armadura +4: A criatura tem uma\n- carapaça dura.\n",
                            "Armadura +4: A criatura tem uma carapaça dura.")
        self.assertIn("- Armadura +4: A criatura tem uma carapaça dura.", out)

    def test_uppercase_options_stay(self):
        text = "- Aumentar um atributo em um tipo de dado, ou\n- Escolher uma nova Vantagem.\n"
        self.assertEqual(self.run_step(text, text.replace("- ", "")), text)


class TestWatermark(unittest.TestCase):
    WM = "Licenciado para Fulano de Tal fulano@example.com"

    def test_removed_and_never_reported(self):
        ctx = ctx_with(repeated_lines=[(self.WM, self.WM.lower(), 0.9, "watermark")])
        md = f"`📄 Pág. 1`\n\n## Magia {self.WM}\n\nTexto da página.\n"
        out = RemoveRepeatedLines().run(ctx, Document(md)).text
        self.assertNotIn("Fulano", out)
        self.assertIn("## Magia", out)
        report = ctx.report.to_text()
        self.assertNotIn("Fulano", report)
        self.assertNotIn("example.com", report)

    def test_header_before_heading_kept(self):
        """'CAPÍTULO 3' + '# Magia' is a chapter opening, not the running header"""
        ctx = ctx_with(repeated_lines=[("CAPÍTULO 3", "capítulo #", 0.4, "header")])
        md = "`📄 Pág. 1`\n\nCAPÍTULO 3\n\n# Magia\n\n`📄 Pág. 2`\n\nCAPÍTULO 3\n\nTexto.\n"
        out = RemoveRepeatedLines().run(ctx, Document(md)).text
        self.assertEqual(out.count("CAPÍTULO 3"), 1)
        self.assertLess(out.index("CAPÍTULO 3"), out.index("# Magia"))


class TestSideTabs(unittest.TestCase):
    """Compêndio PDF 79: bookmark 'Regras dos Campos de Caça', heading split in two
    lines, the second equal to the chapter tab 'CAMPOS DE CAÇA'."""
    MD = "`📄 Pág. 1`\n\n## REGRAS DOS\n\n## CAMPOS DE CAÇA\n\nTexto.\n\nCAMPOS DE CAÇA\n"

    def run_step(self, **params):
        from pdf2md.pdf.bookmarks import Bookmark
        from pdf2md.steps.post.remove_side_tabs import RemoveSideTabs
        ctx = ctx_with(side_tabs={1: {compact("CAMPOS DE CAÇA"): "CAMPOS DE CAÇA"}},
                       bookmarks=[Bookmark("Regras dos  Campos de Caça ", 2, 1, False)])
        return RemoveSideTabs(**params).run(ctx, Document(self.MD, 0)).text

    def test_heading_part_of_bookmark_kept(self):
        out = self.run_step()
        self.assertIn("## CAMPOS DE CAÇA", out)
        self.assertNotIn("\nCAMPOS DE CAÇA\n", out)       # the plain tab line still goes

    def test_old_behaviour_when_off(self):
        self.assertNotIn("CAMPOS DE CAÇA", self.run_step(keep_bookmark_parts=False))


class TestHeadings(unittest.TestCase):
    def test_labels(self):
        for text in ("Habilidades Especiais:", "Perícias:", "Nível de Medo: 4", "FEAR LEVEL: 2"):
            with self.subTest(text=text):
                self.assertTrue(is_label(text))
        for text in ("Tabela 1-2: Raças", "Capítulo 4: Equipamento e Armas Antigas"):
            with self.subTest(text=text):
                self.assertFalse(is_label(text))

    def test_fake_headings(self):
        for text in ("d20 Efeito", "Carta Resultado", "$400", "12 / 15", "Atributos: Agilidade d6",
                     "For 5, Des 4, Con 1, Int -5", "ND 1/4", "Custo Peso"):
            with self.subTest(text=text):
                self.assertTrue(is_fake_heading(text))
        for text in ("Bônus De Cobertura", "Magia", "Equipamento Antigo"):
            with self.subTest(text=text):
                self.assertFalse(is_fake_heading(text))


if __name__ == "__main__":
    unittest.main()


class FakePage:
    """pypdf-like page: extract_text(visitor_text=...) yields (text, x, y) pieces."""

    def __init__(self, pieces, width=400, height=600, font="/ABCDEF+Palatino", size=9):
        self.pieces, self.font, self.size = pieces, font, size
        self.mediabox = SimpleNamespace(width=width, height=height)

    def extract_text(self, visitor_text=None, **_kw):
        for text, x, y in self.pieces:
            visitor_text(text, [1, 0, 0, 1, 0, 0], [1, 0, 0, 1, x, y], {"/BaseFont": self.font}, self.size)
        return "\n".join(t for t, _x, _y in self.pieces)


def two_columns(left, right):
    """Lines top-down: left column at x=40, right at x=220."""
    return ([(t, 40, 560 - 12 * k) for k, t in enumerate(left)]
            + [(t, 220, 560 - 12 * k) for k, t in enumerate(right)])


class TestPositionCheck(unittest.TestCase):
    A_END = "Isso ajudará muito as personagens quando o grupo"
    B_START = "precisar de ajuda durante a aventura toda."

    def check(self, pages, page_a=1, page_b=1):
        from pdf2md.pdf.text import continues_by_position
        reader = SimpleNamespace(pages=pages)
        return continues_by_position(reader, page_a, page_b, self.A_END, self.B_START, 20, 2.0)

    def test_foot_of_left_column_to_top_of_right(self):
        page = FakePage(two_columns(["linha de cima da coluna", self.A_END],
                                    [self.B_START, "outra linha embaixo"]))
        self.assertTrue(self.check([page])[0])

    def test_a_not_at_the_foot_refused(self):
        """Kang (Livro de Regras PDF 135): A is followed by more text in its column"""
        page = FakePage(two_columns([self.A_END, "Kwan como um cadáver e mais"], [self.B_START]))
        ok, why = self.check([page])
        self.assertFalse(ok)
        self.assertIn("pé da coluna", why)

    def test_b_not_at_the_top_refused(self):
        page = FakePage(two_columns([self.A_END], ["texto de outro trecho qualquer", self.B_START]))
        self.assertFalse(self.check([page])[0])

    def test_next_page_first_column(self):
        p1 = FakePage(two_columns(["coluna esquerda inteira"], ["coluna direita", self.A_END]))
        p2 = FakePage(two_columns([self.B_START, "mais texto"], ["direita da página dois"]))
        self.assertTrue(self.check([p1, p2], 1, 2)[0])

    def test_different_font_refused(self):
        page = FakePage(two_columns(["x" * 30, self.A_END], [self.B_START]))
        other = FakePage(two_columns(["x" * 30, self.A_END], [self.B_START]), size=12)
        page.pieces = page.pieces[:2]
        other.pieces = other.pieces[2:]

        class Mixed(FakePage):
            def extract_text(self, visitor_text=None, **_kw):
                page.extract_text(visitor_text)
                other.extract_text(visitor_text)
        self.assertEqual(self.check([Mixed([])]), (False, "fonte diferente"))


class TestUppercaseListContinuation(unittest.TestCase):
    def run_step(self, text, pdf, on=True):
        step = JoinSplitListItems(uppercase_continuation=on)
        return step.run(ctx_with(compact(pdf)), Document(text)).text

    def test_joined_when_on(self):
        text = "- Destemido: Imune a Medo e\n- Intimidar.\n"
        self.assertIn("- Destemido: Imune a Medo e Intimidar.", self.run_step(text, "Destemido: Imune a Medo e Intimidar."))
        self.assertEqual(self.run_step(text, "Destemido: Imune a Medo e Intimidar.", on=False), text)

    def test_options_never_joined(self):
        """'…, ou' + 'Escolher uma Vantagem': no 'Name:' in A, B without final period"""
        text = "- Aumentar um atributo em um tipo de dado, ou\n- Escolher uma nova Vantagem\n"
        self.assertEqual(self.run_step(text, text.replace("- ", "")), text)

    def test_long_or_labelled_b_not_joined(self):
        for b in ("- Intimidar: veja a página 40.",
                  "- Intimidar outras criaturas que estejam muito perto do grupo inteiro."):
            text = f"- Destemido: Imune a Medo e\n{b}\n"
            with self.subTest(b=b):
                self.assertEqual(self.run_step(text, text.replace("- ", "")), text)
