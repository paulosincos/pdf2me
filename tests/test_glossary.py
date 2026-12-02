"""Glossary extractor (README.md, "Glossary and translation"), with short made-up text (no book text:
runs on a clean clone)."""

import tempfile
import unittest
from pathlib import Path

from pdf2md.glossary import table
from pdf2md.glossary.align import Scorer, align
from pdf2md.glossary.sources import anchors, parse_sections, title_case
from pdf2md.report import Report
from pdf2md.services import DEFAULTS

P = DEFAULTS["glossary"]


def term(en, pt, status="official", **kw):
    return table.Term(en=en, pt=pt, status=status, **kw)


class TestTable(unittest.TestCase):
    def roundtrip(self, text):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "g.tsv"
            path.write_text(text, encoding="utf-8")
            return table.load(path)

    def test_hand_made_file(self):
        """Columns in any order, missing ones, spaces, comments; no status = reviewed"""
        terms = self.roundtrip("# my glossary\npt\ten\n Vantagem \tEdge\n\nDeadlands\tDeadlands\n")
        self.assertEqual([(t.en, t.pt, t.status) for t in terms],
                         [("Edge", "Vantagem", "reviewed"), ("Deadlands", "Deadlands", "reviewed")])

    def test_keep_without_pt(self):
        terms = self.roundtrip("en\tpt\tstatus\nhombre\t\tkeep\n")
        self.assertEqual(terms[0].pt, "hombre")

    def test_errors_name_the_line(self):
        for text, what in (("en\tpt\tstatus\nEdge\tVantagem\tok\n", "status"),
                           ("en\tpt\tconfidence\nEdge\tVantagem\talta\n", "confidence"),
                           ("en\tpt\nEdge\t\n", "empty pt"),
                           ("en\tportugues\nEdge\tVantagem\n", "header")):
            with self.assertRaises(table.GlossaryError) as cm:
                self.roundtrip(text)
            self.assertIn(what, str(cm.exception))

    def test_save_load(self):
        terms = [term("Edge", "Vantagem", confidence=0.9, cls="rule", source="SWADE 10 / 12"),
                 term("Agility", "Agilidade", "reviewed", variants="Agility's=da Agilidade")]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sub" / "g.tsv"
            table.save(path, terms)
            back = table.load(path)
        self.assertEqual(sorted(back, key=lambda t: t.en), sorted(terms, key=lambda t: t.en))
        self.assertEqual(back[0].variant_pairs() or back[1].variant_pairs(),
                         [("Agility's", "da Agilidade")])


class TestMerge(unittest.TestCase):
    def test_manual_rows_are_never_changed(self):
        rep = Report()
        existing = [term("Edge", "Vantagem", "reviewed"), term("Deadlands", "Deadlands", "keep"),
                    term("Dodge", "Esquivar", "rejected")]
        found = [term("Edge", "Talento"), term("Deadlands", "Deadlands"), term("Dodge", "Esquivar")]
        out = table.merge(existing, found, rep)
        self.assertEqual(sorted((t.en, t.pt, t.status) for t in out),
                         [("Deadlands", "Deadlands", "keep"), ("Dodge", "Esquivar", "rejected"),
                          ("Edge", "Vantagem", "reviewed")])
        # only the different translation of a reviewed row goes to the report
        self.assertEqual(rep.review_count, 1)
        self.assertIn("Talento", rep.entries[0].message)

    def test_automatic_rows_are_regenerated(self):
        out = table.merge([term("Dodge", "Errado")], [term("Dodge", "Esquiva")])
        self.assertEqual([(t.en, t.pt) for t in out], [("Dodge", "Esquiva")])

    def test_same_translation_joined(self):
        out = table.merge([], [term("Fear", "Medo", "proposed", confidence=0.6, source="A"),
                               term("fear", "Medo", "official", confidence=0.9, source="B")])
        self.assertEqual(len(out), 1)
        self.assertEqual((out[0].status, out[0].confidence, out[0].source), ("official", 0.9, "A; B"))

    def test_different_translations_divergent(self):
        out = table.merge([], [term("Marshal", "Delegado", source="A"),
                               term("Marshal", "Xerife", source="B"),
                               term("Marshal", "Delegado", source="C")])
        self.assertEqual((out[0].status, out[0].pt), ("divergent", "Delegado | Xerife"))
        self.assertEqual(out[0].options(), ["Delegado", "Xerife"])


class TestSources(unittest.TestCase):
    MD = ("`📄 Pág. 10`\n\n# VANTAGENS\n\nTexto.\n\n## AMBIDESTRO\n\n##### REQUISITOS: Novato\n\n"
          "Corpo com d8 e +2.\n\n![Image](x_files/a.png)\n\n`📄 Pág. 11`\n\n## RICO\n\nMais.\n")

    def test_sections_pages_and_tree(self):
        secs = parse_sections(self.MD, ["Requisitos"])
        self.assertEqual([(s.title, s.level, s.page) for s in secs],
                         [("VANTAGENS", 1, 10), ("AMBIDESTRO", 2, 10), ("RICO", 2, 11)])
        self.assertEqual(secs[0].children, [1, 2])
        # the "REQUISITOS" heading is body text; images are left out
        self.assertEqual(secs[1].body, "REQUISITOS: Novato\nCorpo com d8 e +2.")

    def test_anchors(self):
        a = anchors("Agility d8+, 2d6+1 damage, −2 penalty, 1,000 or 1.000; see page 117")
        self.assertEqual(a, {"d8": 1, "2d6+1": 1, "-2": 1, "1000": 2})

    def test_title_case(self):
        self.assertEqual(title_case("DURO DE MATAR", "pt"), "Duro de Matar")
        self.assertEqual(title_case("ROCK AND ROLL!", "en"), "Rock and Roll!")


def sec_md(items):
    """Markdown from (level, title, body) tuples, one page per item."""
    return "\n\n".join(f"`📄 Pág. {k + 1}`\n\n{'#' * lvl} {title}\n\n{body}"
                       for k, (lvl, title, body) in enumerate(items))


class TestAlign(unittest.TestCase):
    def test_gaps_on_both_sides(self):
        """EN has a section the PT edition lacks and vice versa: never forced"""
        en = parse_sections(sec_md([(1, "Rules", "d6 d8 +2"), (2, "Extra Box", "7 9 11"),
                                    (1, "Combat", "d10 +4 -1"), (1, "Gear", "100 250 d4")]))
        pt = parse_sections(sec_md([(1, "Regras", "d6 d8 +2"), (1, "Combate", "d10 +4 -1"),
                                    (2, "Quadro Novo", "33 44 55"), (1, "Equipamento", "100 250 d4")]))
        p = dict(P, max_drift=1.0, drift_weight=1.0)   # 4-page "books": one page = 33%
        pairs = align(en, pt, Scorer(en, pt, p))
        got = [(a.en.title if a.en else None, a.pt.title if a.pt else None) for a in pairs]
        self.assertIn(("Rules", "Regras"), got)
        self.assertIn(("Combat", "Combate"), got)
        self.assertIn(("Gear", "Equipamento"), got)
        self.assertIn(("Extra Box", None), got)
        self.assertIn((None, "Quadro Novo"), got)


class TestContent(unittest.TestCase):
    # a list sorted alphabetically in each language: the order says nothing
    EN = [(1, "Combat Edges", "Edges for fighters."),
          (2, "Block", "Requirements: Seasoned, Fighting d8+\n+1 Parry, 7 gang"),
          (2, "Improved Block", "Requirements: Veteran, Block\n+2 Parry instead, 11 gang"),
          (2, "Dodge", "Requirements: Seasoned, Agility d8+\n-2 to hit, 13 shots"),
          (2, "Improved Dodge", "Requirements: Seasoned, Dodge\n+2 to Evasion, 17 times"),
          (2, "Frenzy", "Requirements: Seasoned, Fighting d10+\nextra 19 die")]
    PT = [(1, "Vantagens de Combate", "Vantagens para lutadores."),
          (2, "Bloquear", "Requisitos: Experiente, Lutar d8+\n+1 Aparar, 7 gangues"),
          (2, "Bloquear Aprimorado", "Requisitos: Veterano, Bloquear\n+2 Aparar, 11 gangues"),
          (2, "Esquiva", "Requisitos: Experiente, Agilidade d8+\n-2 para acertar, 13 tiros"),
          (2, "Esquiva Aprimorada", "Requisitos: Experiente, Esquiva\n+2 em Evasão, 17 vezes"),
          (2, "Frenesi", "Requisitos: Experiente, Lutar d10+\ndado extra 19")]

    def pairs(self, en_items, pt_items, **params):
        from pdf2md.glossary.align import align_books
        en, pt = parse_sections(sec_md(en_items)), parse_sections(sec_md(pt_items))
        p = dict(P, max_drift=1.0, drift_weight=1.0, content_drift_weight=0.0, **params)
        return {(a.en.name, a.pt.name): a.how for a in align_books(en, pt, Scorer(en, pt, p))
                if a.matched}

    def test_reversed_list(self):
        """PT list in another order: matched by content, not by position"""
        got = self.pairs(self.EN, [self.PT[0]] + self.PT[1:][::-1])
        for en, pt in (("Block", "Bloquear"), ("Improved Block", "Bloquear Aprimorado"),
                       ("Dodge", "Esquiva"), ("Improved Dodge", "Esquiva Aprimorada"),
                       ("Frenzy", "Frenesi")):
            self.assertIn((en, pt), got)

    def test_twins_not_matched_by_elimination(self):
        """Two items with the same content are never told apart by elimination"""
        en = [(1, "Edges", "x"), (2, "Alpha", "Req d6 d8 3"), (2, "Beta", "Req d6 d8 3")]
        pt = [(1, "Vantagens", "x"), (2, "Gama", "Req d6 d8 3"), (2, "Delta", "Req d6 d8 3")]
        got = self.pairs(en, pt)
        self.assertFalse({k for k, how in got.items() if how == "content" and k[0] in ("Alpha", "Beta")})

    def test_composition(self):
        from pdf2md.glossary.content import ContentMatcher, _contains
        self.assertTrue(_contains(["armaduras", "modernas"], ["armadura"]))
        self.assertFalse(_contains(["duro", "na", "queda"], ["duro", "de", "matar"]))
        en, pt = parse_sections(sec_md(self.EN)), parse_sections(sec_md(self.PT))
        m = ContentMatcher(en, pt, Scorer(en, pt, P), P)
        m._learn(en[3], pt[3])                     # Dodge = Esquiva
        self.assertEqual(m.composition(en[4], pt[4]), 1)   # Improved Dodge x Esquiva Aprimorada
        self.assertEqual(m.composition(en[4], pt[2]), 0)   # x Bloquear Aprimorado: no evidence


class TestStats(unittest.TestCase):
    def test_items(self):
        from pdf2md.glossary.stats import items
        text = ("They lurk in caves. Atributos: Agilidade d8, Astúcia d4 (A), Força d12+2\n"
                "Movimentação: 6; Aparar: 5; Resistência: 7 (2)")
        self.assertEqual(items(text, set()), [
            ("Agilidade", "die d8"), ("Astúcia", "die d4"), ("Força", "die d12+2"),
            ("Movimentação", "number 6"), ("Aparar", "number 5"), ("Resistência", "number 7")])

    def test_votes(self):
        """Attributes in the same order: votes by position; skills sorted
        alphabetically per language: votes by value over many creatures"""
        from types import SimpleNamespace as NS
        from pdf2md.glossary.stats import terms_from_votes, vote

        def sec(body):
            return NS(body=body)
        creatures = [
            ("Agility d6, Smarts d8, Spirit d4, Fighting d10, Notice d6",
             "Agilidade d6, Astúcia d8, Espírito d4, Lutar d10, Perceber d6"),
            ("Agility d8, Smarts d4, Spirit d6, Fighting d6, Notice d12",
             "Agilidade d8, Astúcia d4, Espírito d6, Lutar d6, Perceber d12"),
            ("Agility d10, Smarts d6, Spirit d8, Fighting d4, Notice d8",
             "Agilidade d10, Astúcia d6, Espírito d8, Perceber d8, Lutar d4"),
            ("Agility d4, Smarts d10, Spirit d12, Fighting d8, Notice d4",
             "Agilidade d4, Astúcia d10, Espírito d12, Perceber d4, Lutar d8"),
            ("Requirements: Novice, Agility d8+", "Requisitos: Novato, Agilidade d8+"),
            ("Requirements: Novice, Smarts d6+", "Requisitos: Novato, Astúcia d6+"),
            ("Requirements: Novice, Spirit d6+", "Requisitos: Novato, Espírito d6+"),
            ("Requirements: Novice", "Requisitos: Novato"),
        ]
        pairs = [NS(matched=True, how="content", en=sec(a), pt=sec(b)) for a, b in creatures]
        p = dict(P, stat_min_votes=3.0)
        votes, spelling, decided, labels = vote(pairs, p)
        got = {t.en: (t.pt, t.status) for t in terms_from_votes(votes, spelling, decided, labels,
                                                                  "X", p)}
        for en, pt in (("Agility", "Agilidade"), ("Smarts", "Astúcia"), ("Spirit", "Espírito"),
                       ("Fighting", "Lutar"), ("Notice", "Perceber"), ("Novice", "Novato")):
            self.assertEqual(got.get(en), (pt, "official"), en)


class TestTerms(unittest.TestCase):
    def test_clean_title(self):
        from pdf2md.glossary.extract import clean_title
        pre, suf = P["title_prefix_pattern"], P["title_suffix_pattern"]
        for raw, want in (("3. Attributes", "Attributes"), ("cDevil Bat King", "Devil Bat King"),
                          ("c Hangin' Judge", "Hangin' Judge"), ("a Lonely Place", "A Lonely Place"),
                          ("Setting Rules Chapter", "Setting Rules"),
                          ("Capítulo Cinco: Poderes", "Poderes"), ("* Persuadir (Espírito)",
                                                                  "Persuadir (Espírito)"),
                          ("Armor Piercing\\ (AP)", "Armor Piercing (AP)"),
                          ("Half\\-Folk", "Half-Folk"), ("Glow/ Shroud", "Glow/Shroud")):
            self.assertEqual(clean_title(raw, pre, suf), want)
        # PT keeps a lowercase start, so term_problem sees the cut heading
        self.assertEqual(clean_title("de Liderança", pre, suf, capitalize=False), "de Liderança")

    def test_same_number(self):
        from pdf2md.glossary.extract import same_number
        self.assertFalse(same_number("Android", "Androides"))
        self.assertTrue(same_number("Aces", "Ases"))
        self.assertTrue(same_number("Dodge", "Esquiva"))

    def test_term_problem(self):
        from pdf2md.glossary.extract import term_problem
        self.assertIsNone(term_problem("Mr. Fix It", "en", P))
        self.assertIsNone(term_problem("Support Vs. Test", "en", P))
        self.assertIsNotNone(term_problem("Notes: 5 meals; keeps one week", "en", P))
        self.assertIsNotNone(term_problem("de Liderança", "pt", P))
        self.assertIsNotNone(term_problem("O Fim da Guerra das", "pt", P))
        self.assertIsNotNone(term_problem("D D Red", "en", P))


if __name__ == "__main__":
    unittest.main()
