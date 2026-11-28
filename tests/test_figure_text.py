"""Rules for real PDF text under figures and glued blocks (PDF2MD.md §5.15,
§5.22-5.24). No PDF needed: inputs copied from the measured cases."""

import unittest
from types import SimpleNamespace

from pdf2md.steps.process.detect_title_banners import ends_in_number, format_real_text, splice_into_items
from pdf2md.steps.process.split_jumped_text import font_name, main_font
from pdf2md.text import compact, compact_map


def line(text, col=0, x=50.0, y=500):
    return {"text": text, "col": col, "x": x, "y_neg": -y}


class TestCompactMap(unittest.TestCase):
    def test_positions(self):
        text = "Depois, por conta nado"
        c, index = compact_map(text)
        self.assertEqual(c, compact(text))
        self.assertEqual(text[index[c.find("nado")]:], "nado")


class TestTitleRefusals(unittest.TestCase):
    def test_trailing_number(self):
        for text in ("Montante 5 shins", "Criação, p.117", "Custa $400"):
            self.assertTrue(ends_in_number(text), text)
        for text in ("Armas", "Masmorras", "CRIANDO HERÓIS E HEROÍNAS", "Atributos básicos", "CAPÍTULO 1"):
            self.assertFalse(ends_in_number(text), text)


class TestFormatRealText(unittest.TestCase):
    def test_new_paragraph_in_other_column(self):
        lines = [line("Espadas curtas Manoplas", 0, 104, 444), line("Espadas longas", 0, 149, 322),
                 line("Cimitarras", 1, 397, 444), line("Adagas Alfanges", 1, 327, 322)]
        self.assertEqual(format_real_text(lines).split("\n\n"),
                         ["Espadas curtas Manoplas Espadas longas", "Cimitarras Adagas Alfanges"])


class TestSplice(unittest.TestCase):
    PDF = compact("Lenórienn caiu, vítima da Aliança Negra dos goblinoides, um exército implacável. "
                  "Depois, por conta de um estratagema de Glórienn, antiga Deusa dos Elfos, os membros "
                  "da raça que não ficaram espalhados pelo Rei- nado foram escravizados pelos minotauros. "
                  "O que sobrou foi um povo mergulhado em amargor.")
    RUN = ("de um estratagema de Glórienn, antiga Deusa dos Elfos, os membros da raça "
           "que não ficaram espalhados pelo Rei-")

    def test_gap_inside_paragraph(self):
        item = SimpleNamespace(text="Lenórienn caiu, vítima da Aliança Negra dos goblinoides, um exército "
                                    "implacável. Depois, por conta nado foram escravizados pelos minotauros. "
                                    "O que sobrou foi um povo mergulhado em amargor.")
        self.assertIsNotNone(splice_into_items(self.RUN, self.PDF, [item], 20))
        self.assertIn("Depois, por conta de um estratagema de Glórienn", item.text)
        self.assertIn("espalhados pelo Reinado foram escravizados", item.text)

    def test_no_gap_no_change(self):
        item = SimpleNamespace(text="Outro parágrafo qualquer, sem a lacuna do texto do PDF.")
        self.assertIsNone(splice_into_items(self.RUN, self.PDF, [item], 20))
        self.assertEqual(item.text, "Outro parágrafo qualquer, sem a lacuna do texto do PDF.")

    def test_end_of_paragraph(self):
        pdf = compact("Algumas vezes eles agem na defesa de seus companheiros, em outras são mais egoístas. "
                      "Seja como for, o lugar deles costuma ser no meio da briga. O tipo do personagem")
        item = SimpleNamespace(text="Algumas vezes eles agem na defesa de seus companheiros, em outras são "
                                    "mais egoístas. Seja como for,")
        other = SimpleNamespace(text="O tipo do personagem é a essência dele.")
        self.assertIsNotNone(splice_into_items("o lugar deles costuma ser no meio da briga.", pdf,
                                               [item, other], 20))
        self.assertTrue(item.text.endswith("Seja como for, o lugar deles costuma ser no meio da briga."))
        self.assertEqual(other.text, "O tipo do personagem é a essência dele.")

    def test_end_of_finished_paragraph_refused(self):
        pdf = compact("Uma frase completa termina aqui com ponto. o resto escondido sob a figura. Outro")
        item = SimpleNamespace(text="Uma frase completa termina aqui com ponto.")
        self.assertIsNone(splice_into_items("o resto escondido sob a figura.", pdf, [item], 20))


class TestFonts(unittest.TestCase):
    def test_font_name_keeps_style(self):
        self.assertEqual(font_name("/KDXUFT+IowanOldStyle-Italic"), "IowanOldStyle-Italic")

    def test_main_font(self):
        pieces = [(0, 0, "(veja o", "Iowan-Roman"), (0, 0, "Capítulo 8: Recompensas", "Iowan-Italic"),
                  (0, 0, "). Algumas criaturas possuem tesouro próprio, outras não.", "Iowan-Roman")]
        self.assertEqual(main_font(pieces), "Iowan-Roman")


if __name__ == "__main__":
    unittest.main()
