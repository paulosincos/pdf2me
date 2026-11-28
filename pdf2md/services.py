"""Services shared by steps and engines (config section ``services``).

Defaults below; a config may override any key, unknown keys are rejected.
"""

from __future__ import annotations

import copy

from .config import ConfigError

DEFAULTS = {
    "ollama": {
        "url": "http://localhost:11434",
        "model": "gemma:gen",
        "retries": 3,           # retry with a 5 s, then 15 s wait
        "timeout": 120,
        "max_tokens": 2500,
    },
    "images": {
        "mode": "auto",           # auto | ocr | model (old --imagens)
        "min_ocr_letters": 40,    # fewer readable letters = drawing (sign, logo, signature)
        "min_triage_score": 0.8,  # OCR score to count a line in the triage
        "min_ocr_agreement": 0.5, # share of OCR words that must be in the model transcription
        "min_transcription": 30,  # shorter = caption; keeps the image
    },
}


def resolve(cfg: dict) -> dict:
    out = copy.deepcopy(DEFAULTS)
    for section, values in (cfg.get("services") or {}).items():
        if section not in out:
            raise ConfigError(f"services.{section} não existe (disponíveis: {', '.join(out)})")
        for key, value in values.items():
            if key not in out[section]:
                raise ConfigError(f"services.{section}.{key} não existe")
            default = out[section][key]
            if isinstance(default, (int, float)) and not isinstance(value, (int, float)):
                raise ConfigError(f"services.{section}.{key} deve ser número, recebeu {value!r}")
            out[section][key] = value
    return out
