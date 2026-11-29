import json
import tempfile
import unittest
from pathlib import Path

from pdf2md import config
from pdf2md.config import ConfigError
from pdf2md.document import Document
from pdf2md.pipeline import Pipeline


class TestConfig(unittest.TestCase):
    def write(self, folder, name, data):
        path = Path(folder) / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_default_loads_and_builds(self):
        Pipeline(config.load("default"))

    def test_extends_overrides_keep_order(self):
        with tempfile.TemporaryDirectory() as d:
            self.write(d, "base.json", {"engine": {"name": "markdown", "params": {"path": "a"}},
                                        "steps": [{"name": "clean_characters"}]})
            child = self.write(d, "child.json", {
                "extends": "base.json",
                "steps": {"clean_characters": {"params": {"max_review_items": 3}}}})
            cfg = config.load(child)
            self.assertEqual(cfg["steps"][0]["params"], {"max_review_items": 3})
            self.assertEqual(cfg["engine"]["params"], {"path": "a"})

    def test_unknown_step_param_and_type(self):
        base = {"engine": {"name": "markdown", "params": {}}, "steps": []}
        for steps in ([{"name": "nope"}],
                      [{"name": "clean_characters", "params": {"nope": 1}}],
                      [{"name": "clean_characters", "params": {"max_review_items": "x"}}]):
            with self.subTest(steps=steps), self.assertRaises(ConfigError):
                Pipeline({**base, "steps": steps})

    def test_cli_overrides(self):
        cfg = config.apply_overrides(config.load("default"),
                                     sets=["clean_characters.review_context=10"],
                                     disable=["clean_characters"])
        step = next(s for s in cfg["steps"] if s["name"] == "clean_characters")
        self.assertEqual((step["enabled"], step["params"]), (False, {"review_context": 10}))
        with self.assertRaises(ConfigError):
            config.apply_overrides(cfg, sets=["clean_characters"])

    def test_list_param_type(self):
        base = {"engine": {"name": "markdown", "params": {}}, "steps": []}
        with self.assertRaises(ConfigError):
            Pipeline({**base, "steps": [{"name": "fix_heading_levels",
                                         "params": {"part_label_words": "PARTE"}}]})

    def test_report_level(self):
        self.assertEqual(config.report_level(config.load("default")), "review")
        with tempfile.TemporaryDirectory() as d:
            self.write(d, "base.json", {"engine": {"name": "markdown"}, "steps": [],
                                        "report": {"level": "all"}})
            child = self.write(d, "child.json", {"extends": "base.json"})
            self.assertEqual(config.report_level(config.load(child)), "all")
        for bad in ({"level": "tudo"}, {"nivel": "all"}):
            with self.subTest(bad=bad), self.assertRaises(ConfigError):
                config.report_level({"report": bad})


class TestReportWrite(unittest.TestCase):
    def test_levels(self):
        from pdf2md.report import Report
        rep = Report()
        rep.add("nível ajustado")
        rep.review("conferir")
        with tempfile.TemporaryDirectory() as d:
            base = Path(d) / "x.md"
            txt, jsonl = rep.write(base)
            text = txt.read_text(encoding="utf-8")
            self.assertIn("[REVISAR] conferir", text)
            self.assertNotIn("nível ajustado", text)
            self.assertIn("1 alterações automáticas omitidas", text)
            self.assertEqual(len(jsonl.read_text(encoding="utf-8").splitlines()), 1)
            txt, jsonl = rep.write(base, "all")
            self.assertEqual(txt.read_text(encoding="utf-8"), rep.to_text())
            self.assertEqual(len(jsonl.read_text(encoding="utf-8").splitlines()), 2)

    def test_details_of_a_review_item_kept(self):
        """'N … NÃO foram unidos:' + one line per case: the cases are not omitted"""
        from pdf2md.report import Report
        rep = Report()
        rep.current_step = "join"
        rep.add("unido: A + B")
        rep.review("2 possíveis parágrafos partidos NÃO foram unidos:")
        rep.add("caso 1")
        rep.add("caso 2")
        rep.current_step = "outro"
        rep.add("alteração de outro passo")
        with tempfile.TemporaryDirectory() as d:
            text = rep.write(Path(d) / "x.md")[0].read_text(encoding="utf-8")
        self.assertIn("NÃO foram unidos:\ncaso 1\ncaso 2\n", text)
        self.assertNotIn("unido: A + B", text)
        self.assertNotIn("outro passo", text)
        self.assertTrue(text.startswith("# 1 itens para revisar; 2 alterações"))


class TestJoinPartLabels(unittest.TestCase):
    def run_join(self, text):
        from pdf2md.report import Report
        from pdf2md.steps.post.fix_heading_levels import FixHeadingLevels
        doc = Document(text)
        FixHeadingLevels()._join_part_labels(doc, Report())
        return doc.text

    def test_joins(self):
        for label in ("**PARTE 2:**", "PARTE 5:"):
            with self.subTest(label=label):
                out = self.run_join(f"`📄 Pág. 1`\n\n{label}\n\n# PERSONAGENS\n\ntexto\n")
                self.assertIn(f"# PARTE {label.strip('*')[6:]} PERSONAGENS\n", out)
                self.assertNotIn(f"{label}\n", out)

    def test_keeps(self):
        for text in ("CHAPTER 1\n# Colorado\n",            # no ":" (Hell on the High Plains)
                     "PARTE 2:\n\ntexto\n\n# PERSONAGENS\n",  # text in between
                     "Parte 2: Personagens\n\n# Outro\n"):   # not a lone label
            with self.subTest(text=text):
                src = f"`📄 Pág. 1`\n\n{text}"
                self.assertEqual(self.run_join(src), Document(src).text)

