import json
import tempfile
import unittest
from pathlib import Path

from pdf2md import config
from pdf2md.config import ConfigError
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
