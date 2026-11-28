"""Builds the steps from a config, validates them and runs them."""

from __future__ import annotations

import time

from . import engines as _engines  # noqa: F401  (registers engines)
from . import steps as _steps      # noqa: F401  (registers steps)
from .config import ConfigError
from .engines.base import ENGINES
from .step import PHASES, REGISTRY

BUILTIN_DATA = frozenset({"source_markdown"})


class Pipeline:
    def __init__(self, cfg: dict):
        eng = cfg.get("engine", {})
        if eng.get("name") not in ENGINES:
            raise ConfigError(f"motor desconhecido: {eng.get('name')!r} "
                              f"(disponíveis: {', '.join(sorted(ENGINES))})")
        try:
            self.engine = ENGINES[eng["name"]](**eng.get("params", {}))
        except ValueError as e:
            raise ConfigError(str(e)) from None
        self.steps, self.skipped = [], []
        seen = set()
        for item in cfg.get("steps", []):
            name = item.get("name")
            if name not in REGISTRY:
                raise ConfigError(f"passo desconhecido: {name!r}")
            if name in seen:
                raise ConfigError(f"passo repetido na config: {name}")
            seen.add(name)
            cls = REGISTRY[name]
            try:
                step = cls(**item.get("params", {}))
            except ValueError as e:
                raise ConfigError(str(e)) from None
            if not item.get("enabled", True):
                self.skipped.append((name, "desabilitado"))
            elif cls.engines and self.engine.name not in cls.engines:
                self.skipped.append((name, f"não se aplica ao motor '{self.engine.name}'"))
            else:
                self.steps.append(step)
        self.validate()

    def validate(self) -> None:
        provided = set(BUILTIN_DATA)
        done: set[str] = set()
        enabled = {s.name for s in self.steps}
        last_phase = 0
        for step in self.steps:
            phase = PHASES.index(step.phase)
            if phase < last_phase:
                raise ConfigError(f"passo '{step.name}' (fase {step.phase}) está depois de um "
                                  f"passo da fase {PHASES[last_phase]}")
            last_phase = phase
            missing = step.requires - provided
            if missing:
                raise ConfigError(f"passo '{step.name}' precisa de {sorted(missing)}, que nenhum "
                                  f"passo habilitado antes dele fornece")
            pending = (step.after & enabled) - done
            if pending:
                raise ConfigError(f"passo '{step.name}' deve vir depois de {sorted(pending)}")
            provided |= step.provides
            done.add(step.name)

    def run(self, ctx):
        """Runs everything and returns the final Document."""
        timings = {}

        def run_step(step, doc):
            ctx.report.current_step = step.name
            for key in step.uses:
                ctx.data.setdefault(key, None)
            t0 = time.perf_counter()
            result = step.run(ctx, doc)
            timings[step.name] = time.perf_counter() - t0
            return result

        by_phase = {ph: [s for s in self.steps if s.phase == ph] for ph in PHASES}
        for step in by_phase["pre"]:
            run_step(step, None)
        ctx.report.current_step = f"engine:{self.engine.name}"
        self.engine.load(ctx)
        for step in by_phase["process"]:
            run_step(step, None)
        ctx.report.current_step = f"engine:{self.engine.name}"
        doc = self.engine.export(ctx)
        for step in by_phase["post"] + by_phase["output"]:
            doc = run_step(step, doc)
            if doc is None:
                raise RuntimeError(f"passo '{step.name}' não devolveu o documento")
        ctx.data["timings"] = timings
        return doc
