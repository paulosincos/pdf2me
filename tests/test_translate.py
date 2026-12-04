"""Translator (README.md, "Glossary and translation"), with short made-up text and a fake model (no
book text, no Ollama: runs on a clean clone)."""

import contextlib
import io
import json
import re
import tempfile
import unittest
from pathlib import Path

from pdf2md import config as config_mod
from pdf2md.context import Context
from pdf2md.glossary.table import Term, save
from pdf2md.pipeline import Pipeline
from pdf2md.translate.blocks import join, split
from pdf2md.translate.checks import check
from pdf2md.translate.direct import translate_direct
from pdf2md.translate.lookup import Glossary, present
from pdf2md.translate.model import parse_answer
from pdf2md.translate.protect import protect, restore, tags

MD = """`📄 Pág. 3`

# THE SALOON

A *quiet* place where the **Marshal** drinks. See [the map](mapa.md) and `code`.

![Image](x_files/a.png)

- Agility d6, Smarts d8
- One more item

| Weapon | Damage |
|---|---|
| Colt | 2d6+1 |

> [!note] RELIC: THE HAND
> It grants +2 to Spirit rolls.
>
> - Power: once per day

Attributes: Agility d6, Smarts d10
"""

CHECKS = {"english_words": ["the", "of", "and", "with", "to"], "max_english_words": 3,
          "length_min_words": 12, "length_ratio_min": 0.75, "length_ratio_max": 1.8}


def terms():
    return [Term("Agility", "Agilidade"), Term("Smarts", "Astúcia"), Term("Attributes", "Atributos"),
            Term("Marshal", "Delegado", variants="Marshals=Delegados"),
            Term("Ghost Rock", "Rocha Fantasma"), Term("Quick", "Rápido"),
            Term("Deadlands", "", status="keep"), Term("Fear", "Medo | Pavor", status="divergent"),
            Term("Spirit", "Espírito")]


class TestBlocks(unittest.TestCase):
    def test_roundtrip(self):
        segs = split(MD)
        self.assertEqual(join(segs), MD)
        kinds = [s.kind for s in segs if s.translatable]
        # "2d6+1" alone is not translatable
        self.assertEqual(kinds, ["heading", "paragraph", "item", "item", "cell", "cell", "cell",
                                 "callout_title", "callout", "callout", "paragraph"])
        self.assertTrue(all(s.page == 3 for s in segs if s.translatable))

    def test_translation_replaces_only_text(self):
        segs = split("## A\n\n- b\n")
        for s in segs:
            if s.translatable:
                s.translation = s.text.upper()
        self.assertEqual(join(segs), "## A\n\n- B\n")


class TestProtect(unittest.TestCase):
    def test_roundtrip_and_tags(self):
        text = "A *quiet* place, **Marshal**, [the map](m.md), `📄 Pág. 4` and ![i](a.png)."
        prot, table = protect(text)
        self.assertNotIn("*", prot)
        self.assertEqual(restore(prot, table), text)
        self.assertEqual(sum(tags(prot).values()), 8)   # i, /i, b, /b, a, /a, code, image


class TestLookup(unittest.TestCase):
    def test_find(self):
        g = Glossary(terms())
        hits = g.find("The Marshals ride. GHOST ROCK burns; ghost rock is common. Quick thinking.")
        found = [(h.term.en, h.plural, h.enforced) for h in hits]
        self.assertIn(("Marshal", False, True), found)      # by its variant "Marshals"
        self.assertEqual(g.find("The Marshals ride.")[0].variant_pt, "Delegados")
        self.assertIn(("Ghost Rock", False, True), found)   # capitals, two words
        self.assertIn(("Quick", False, False), found)       # sentence start: only a hint
        self.assertEqual(sum(1 for f in found if f[0] == "Ghost Rock"), 1)   # not lowercase
        self.assertNotIn("Fear", [h.term.en for h in g.find("Fear grips them.")])   # divergent

    def test_present(self):
        self.assertTrue(present("os Delegados chegam", ["Delegado"]))
        self.assertTrue(present("pela Agência", ["A Agência"]))
        self.assertTrue(present("Esquiva Aprimorada", ["Esquiva Aprimorado"]))
        self.assertFalse(present("Agilidade", ["Astúcia"]))


class TestDirect(unittest.TestCase):
    def test_stat_line(self):
        g = Glossary(terms())
        text = "Attributes: Agility d6, Smarts d10"
        self.assertEqual(translate_direct(text, g.find(text), {"and": "e"}),
                         "Atributos: Agilidade d6, Astúcia d10")

    def test_refused(self):
        g = Glossary(terms())
        for text in ("Agility Smarts", "Agility d6 for everyone", "Spirits: 3"):
            # two terms glued; a word to translate; plural with no variant
            self.assertIsNone(translate_direct(text, g.find(text), {"and": "e"}), text)
        text = "Marshals: 3"
        self.assertEqual(translate_direct(text, g.find(text), {}), "Delegados: 3")


class TestChecks(unittest.TestCase):
    def problems(self, src, tr):
        return check(src, tr, Glossary(terms()).find(src), CHECKS)

    def test_ok(self):
        self.assertEqual(self.problems("The <b>Marshal</b> rolls 2d6+1.", "O <b>Delegado</b> rola 2d6+1."),
                         [])

    def test_each_problem(self):
        cases = [("The <b>Marshal</b> rolls.", "O Delegado rola.", "tags"),
                 ("He rolls 2d6+1 and gets +2.", "Ele rola 2d6 e ganha +2.", "numbers"),
                 ("The Marshal rolls.", "O Xerife rola.", "Delegado"),
                 ("The man rides into the town with the horse.", "The man rides into the town with o "
                  "cavalo.", "English"),
                 ("The posse rides at dawn and the town sleeps quietly through the long night.",
                  "O bando parte.", "too short")]
        for src, tr, what in cases:
            self.assertTrue(any(what in p for p in self.problems(src, tr)), (src, what))

    def test_index_entry_unchanged(self):
        self.assertEqual(self.problems("Jesse James 180, 23", "Jesse James 180, 23"), [])
        self.assertTrue(self.problems("Area Effect Attacks", "Area Effect Attacks"))

    def test_century(self):
        self.assertEqual(self.problems("Arrived in the 18th century.", "Chegaram no século XVIII."), [])


class TestModelAnswer(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_answer('```json\n["a", "b"]\n```', 2), ["a", "b"])
        self.assertIsNone(parse_answer('["a"]', 2))
        self.assertIsNone(parse_answer("no idea", 1))


# -- the whole translation, with a fake model -----------------------------------

WORDS = {"the": "o", "a": "um", "quiet": "tranquilo", "place": "lugar", "where": "onde",
         "drinks": "bebe", "see": "veja", "map": "mapa", "and": "e", "saloon": "saloon",
         "one": "um", "more": "outro", "item": "item", "weapon": "arma", "damage": "dano",
         "relic": "relíquia", "hand": "mão", "it": "ela", "grants": "concede", "to": "a",
         "rolls": "rolagens", "power": "poder", "once": "uma vez", "per": "por", "day": "dia",
         "marshal": "Delegado", "spirit": "Espírito", "agility": "Agilidade", "smarts": "Astúcia",
         "colt": "Colt"}


class FakeModel:
    model = cache_name = "fake"

    def __init__(self, refuse=()):
        self.calls, self.items, self.refuse = 0, 0, set(refuse)

    def check(self):
        pass

    def chat(self, prompt, **_kw):
        self.calls += 1
        items = json.loads(prompt[prompt.rfind("\n["):])
        self.items += len(items)
        out = []
        for item in items:
            if any(r in item for r in self.refuse):
                out.append(item)            # comes back untranslated: must be refused
                continue
            # words outside the tags (<b>, <a2>, <x1/>) only
            out.append(re.sub(r"<[^<>]+>|[A-Za-z]+", lambda m: m.group(0) if m.group(0)[0] == "<"
                              else WORDS.get(m.group(0).lower(), m.group(0)), item))
        return json.dumps(out, ensure_ascii=False)


class TestPipeline(unittest.TestCase):
    def run_translation(self, folder, model, **step_params):
        md = folder / "book.md"
        md.write_text(MD, encoding="utf-8")
        gl = folder / "g.tsv"
        save(gl, terms())
        cfg = config_mod.load("translate")
        cfg["engine"]["params"]["path"] = str(md)
        for s in cfg["steps"]:
            s["params"] = dict(step_params.get(s["name"], {}))
        cfg["steps"][1]["params"]["path"] = str(gl)
        cfg["steps"][3]["params"]["cache_dir"] = str(folder / "cache")
        ctx = Context(pdf_path=None, config=cfg)
        ctx.data["source_name"] = md.name
        ctx.output_md = folder / "book.pt.md"
        ctx._services["llm"] = model
        with contextlib.redirect_stdout(io.StringIO()):
            doc = Pipeline(cfg).run(ctx)
        return doc.text, ctx

    def test_translation(self):
        with tempfile.TemporaryDirectory() as d:
            model = FakeModel(refuse=["Spirit"])
            text, ctx = self.run_translation(Path(d), model,
                                             assemble_translation={"side_by_side": True})
            self.assertIn("Atributos: Agilidade d6, Astúcia d10", text)      # direct
            self.assertIn("**Delegado**", text)                               # markup restored
            self.assertIn("[o mapa](mapa.md)", text)
            self.assertIn("It grants +2 to Spirit rolls.", text)              # refused: original
            self.assertTrue(ctx.report.review_count >= 1)
            self.assertTrue((Path(d) / "book.side-by-side.md").is_file())
            # second run: everything that passed comes from the cache; only the refused
            # segment goes to the model again (in its batch, then the retry)
            model2 = FakeModel(refuse=["Spirit"])
            text2, _ = self.run_translation(Path(d), model2)
            self.assertEqual(text2, text)
            self.assertGreater(model.items, 2)
            self.assertEqual(model2.items, 2)


if __name__ == "__main__":
    unittest.main()
