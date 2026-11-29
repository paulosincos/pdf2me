"""JSON configuration.

Format (see configs/default.json)::

    {
      "extends": "default",             # optional: base config (name in configs/ or path)
      "engine": {"name": "docling", "params": {...}},
      "steps": [ {"name": "...", "enabled": true, "params": {...}}, ... ],
      "services": {"ollama": {...}, "images": {...}},   # see services.py
      "offset": "auto",                 # optional; PDF page - printed page
      "report": {"level": "review"}     # optional; "review" (default) or "all"
    }

In a config that ``extends`` another one:

- ``engine`` is merged (name and/or params);
- ``steps`` as an **object** ``{"name": {"enabled": false, "params": {...}}}``
  overrides steps of the base, keeping its order;
- ``steps`` as a **list** replaces the base list (and its order) entirely.

Values are validated against the registered steps and engines: an unknown
step, parameter or wrong type is an error, never silently ignored.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

CONFIGS_DIR = Path(__file__).resolve().parent.parent / "configs"


class ConfigError(ValueError):
    pass


def _resolve(ref: str, base_dir: Path) -> Path:
    for candidate in (base_dir / ref, CONFIGS_DIR / ref, CONFIGS_DIR / f"{ref}.json"):
        if candidate.is_file():
            return candidate
    raise ConfigError(f"config não encontrada: {ref}")


def load(ref: str | Path = "default", _seen: tuple = ()) -> dict:
    path = _resolve(str(ref), Path.cwd()) if not Path(ref).is_file() else Path(ref)
    path = path.resolve()
    if path in _seen:
        raise ConfigError(f"'extends' circular: {path}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ConfigError(f"{path.name}: JSON inválido ({e})") from None
    if "extends" not in raw:
        cfg = {"engine": raw.get("engine", {}), "steps": raw.get("steps", []),
               "services": raw.get("services", {})}
    else:
        base = load(_resolve(raw["extends"], path.parent), _seen + (path,))
        cfg = merge(base, raw)
    cfg.setdefault("engine", {}).setdefault("params", {})
    cfg.setdefault("services", {})
    if "offset" in raw:
        cfg["offset"] = raw["offset"]
    if "extends" not in raw and "report" in raw:
        cfg["report"] = dict(raw["report"])
    for s in cfg["steps"]:
        s.setdefault("enabled", True)
        s.setdefault("params", {})
    return cfg


def merge(base: dict, over: dict) -> dict:
    cfg = copy.deepcopy(base)
    if "engine" in over:
        eng = cfg.setdefault("engine", {})
        if "name" in over["engine"]:
            if over["engine"]["name"] != eng.get("name"):
                eng["params"] = {}
            eng["name"] = over["engine"]["name"]
        eng.setdefault("params", {}).update(over["engine"].get("params", {}))
    for section, values in (over.get("services") or {}).items():
        cfg.setdefault("services", {}).setdefault(section, {}).update(values)
    if "offset" in over:
        cfg["offset"] = over["offset"]
    if "report" in over:
        cfg.setdefault("report", {}).update(over["report"])
    steps = over.get("steps")
    if isinstance(steps, list):
        cfg["steps"] = copy.deepcopy(steps)
    elif isinstance(steps, dict):
        by_name = {s["name"]: s for s in cfg["steps"]}
        for name, change in steps.items():
            if name not in by_name:
                raise ConfigError(f"passo '{name}' não existe na config base")
            if "enabled" in change:
                by_name[name]["enabled"] = change["enabled"]
            by_name[name].setdefault("params", {}).update(change.get("params", {}))
    return cfg


def report_level(cfg: dict) -> str:
    """Report verbosity: "review" (default, only [REVISAR] items) or "all"."""
    from .report import LEVELS
    rep = cfg.get("report") or {}
    unknown = set(rep) - {"level"}
    if unknown:
        raise ConfigError(f"report: chave(s) desconhecida(s): {sorted(unknown)}")
    level = rep.get("level", "review")
    if level not in LEVELS:
        raise ConfigError(f"report.level deve ser {' ou '.join(LEVELS)}, recebeu {level!r}")
    return level


def apply_overrides(cfg: dict, *, sets=(), enable=(), disable=(), engine=None,
                    engine_params=None, services=()) -> dict:
    """Command-line overrides: --set step.param=value, --enable/--disable step,
    --service section.key=value."""
    cfg = copy.deepcopy(cfg)
    for item in services:
        key, sep, value = item.partition("=")
        section, dot, name = key.partition(".")
        if not sep or not dot:
            raise ConfigError(f"--service espera secao.chave=valor, recebeu {item!r}")
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            parsed = value
        cfg.setdefault("services", {}).setdefault(section, {})[name] = parsed
    by_name = {s["name"]: s for s in cfg["steps"]}

    def step(name):
        if name not in by_name:
            raise ConfigError(f"passo desconhecido: {name}")
        return by_name[name]

    for name in enable:
        step(name)["enabled"] = True
    for name in disable:
        step(name)["enabled"] = False
    for item in sets:
        key, sep, value = item.partition("=")
        name, dot, param = key.partition(".")
        if not sep or not dot:
            raise ConfigError(f"--set espera passo.parametro=valor, recebeu {item!r}")
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            parsed = value
        step(name)["params"][param] = parsed
    if engine:
        if engine != cfg["engine"].get("name"):
            cfg["engine"] = {"name": engine, "params": {}}
    if engine_params:
        cfg["engine"]["params"].update(engine_params)
    return cfg
