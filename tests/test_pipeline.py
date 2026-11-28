import unittest

from pdf2md.config import ConfigError
from pdf2md.pipeline import Pipeline
from pdf2md.step import REGISTRY, Step, register


def _step(name, phase, **attrs):
    if name not in REGISTRY:
        register(type(name, (Step,), {"name": name, "phase": phase,
                                      "run": lambda self, ctx, doc: doc, **attrs}))
    return {"name": name}


A = _step("t_provides_x", "pre", provides={"x"})
B = _step("t_requires_x", "post", requires={"x"})
C = _step("t_after_b", "post", after={"t_requires_x"})
P = _step("t_process_docling", "process", engines={"docling"})
ENGINE = {"name": "markdown", "params": {"path": ""}}


class TestPipeline(unittest.TestCase):
    def build(self, *steps):
        return Pipeline({"engine": ENGINE, "steps": list(steps)})

    def test_valid_order(self):
        self.build(A, B, C)

    def test_missing_requirement(self):
        with self.assertRaises(ConfigError):
            self.build(B)
        with self.assertRaises(ConfigError):
            self.build({**A, "enabled": False}, B)

    def test_after_constraint_only_when_both_enabled(self):
        with self.assertRaises(ConfigError):
            self.build(A, C, B)
        self.build(A, C, {**B, "enabled": False})

    def test_phase_order(self):
        with self.assertRaises(ConfigError):
            self.build(B, A)

    def test_process_step_skipped_for_other_engine(self):
        pipe = self.build(A, P, B)
        self.assertIn("t_process_docling", dict(pipe.skipped))
