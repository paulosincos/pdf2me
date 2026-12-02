"""Base class and registry of pipeline steps.

A step declares, as class attributes:

- ``name``: unique id used in the JSON config;
- ``phase``: "pre" | "process" | "post" | "output" (see PHASES);
- ``view``: "text" | "pages" - which Document view ``run`` works on
  (only for post/output steps);
- ``params``: parameter names and default values (the JSON can override them;
  unknown names are rejected);
- ``requires``: ``ctx.data`` keys that must have been provided by an earlier
  enabled step (hard dependency);
- ``uses``: keys read if present (soft dependency; absent = ``None``);
- ``provides``: keys this step writes to ``ctx.data``;
- ``after``: names of steps that must run before this one when both are
  enabled (ordering-only constraints, e.g. callouts after tables);
- ``engines``: engines the step works with (skipped with any other engine).
  Required for "process" steps (they read the engine intermediate); optional
  for the others (empty = any engine).

``run(ctx, doc)`` gets the step parameters in ``self.p`` and returns the
Document (post/output) or ``None`` (pre/process).
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import ClassVar

PHASES = ("pre", "process", "post", "output")
REGISTRY: dict[str, type["Step"]] = {}


class Step:
    name: ClassVar[str]
    phase: ClassVar[str]
    view: ClassVar[str] = "text"
    description: ClassVar[str] = ""
    params: ClassVar[dict] = {}
    requires: ClassVar[frozenset] = frozenset()
    uses: ClassVar[frozenset] = frozenset()
    provides: ClassVar[frozenset] = frozenset()
    after: ClassVar[frozenset] = frozenset()
    engines: ClassVar[frozenset] = frozenset()

    def __init__(self, **overrides):
        unknown = set(overrides) - set(self.params)
        if unknown:
            raise ValueError(f"step '{self.name}': unknown parameter(s): {sorted(unknown)}")
        values = dict(self.params)
        for key, value in overrides.items():
            default = values[key]
            if isinstance(default, bool) != isinstance(value, bool) or (
                    isinstance(default, (int, float)) and not isinstance(value, (int, float))) or (
                    isinstance(default, list) != isinstance(value, list)):
                raise ValueError(f"step '{self.name}': '{key}' must be of type "
                                 f"{type(default).__name__}, got {value!r}")
            values[key] = float(value) if isinstance(default, float) else value
        self.p = SimpleNamespace(**values)

    def run(self, ctx, doc):
        raise NotImplementedError


def register(cls: type[Step]) -> type[Step]:
    if cls.phase not in PHASES:
        raise ValueError(f"{cls.__name__}: invalid phase {cls.phase!r}")
    if cls.view not in ("text", "pages"):
        raise ValueError(f"{cls.__name__}: invalid view {cls.view!r}")
    if cls.phase == "process" and not cls.engines:
        raise ValueError(f"{cls.__name__}: a 'process' step must declare engines")
    if cls.name in REGISTRY:
        raise ValueError(f"duplicate step: {cls.name}")
    for attr in ("requires", "uses", "provides", "after", "engines"):
        setattr(cls, attr, frozenset(getattr(cls, attr)))
    REGISTRY[cls.name] = cls
    return cls
