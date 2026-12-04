"""Services shared by steps and engines (config section ``services``).

Defaults below; a config may override any key, unknown keys are rejected.
"""

from __future__ import annotations

import copy

from .config import ConfigError

DEFAULTS = {
    # model provider per use; "" = the "provider" one (README.md, "Services")
    "llm": {
        "provider": "ollama",   # ollama | claude_cli
        "images": "",           # figure transcription
        "text": "",             # short questions (move_boxes)
        "translate": "",        # translate_model
    },
    "ollama": {
        "url": "http://localhost:11434",
        "model": "gemma:gen",
        "retries": 3,           # retry with a 5 s, then 15 s wait
        "timeout": 120,
        "max_tokens": 2500,
    },
    "claude_cli": {
        "command": "claude",    # name on the PATH or full path (~/.local/bin is also searched)
        "model": "sonnet",      # alias or full name (claude --model)
        "retries": 2,
        "timeout": 300,         # seconds per call (process start included)
        "effort": "",           # "" = CLI default; low | medium | high | xhigh | max
    },
    "images": {
        "mode": "auto",           # auto | ocr | model
        "min_ocr_letters": 40,    # fewer readable letters = drawing (sign, logo, signature)
        "min_triage_score": 0.8,  # OCR score to count a line in the triage
        "min_ocr_agreement": 0.5, # share of OCR words that must be in the model transcription
        "min_transcription": 30,  # shorter = caption; keeps the image
    },
    # glossary extractor (command "glossary", README.md, "Glossary and translation")
    "glossary": {
        "body_heading_prefixes": ["Requirements", "Requisitos"],  # "heading" that is body text
        "recase_max_page_distance": 2,  # bookmark used for the case of a heading in capitals
        # section alignment (pair score; positive = likely the same section)
        "gap_penalty": -0.6,
        "max_drift": 0.12,          # max difference of relative position (0..1) for a pair
        "level_weight": 1.0,
        "drift_weight": 20.0,
        "min_anchors": 2,           # dice/numbers needed on both sides to compare anchors
        "anchor_weight": 1.5,
        "min_words_for_length": 30,
        "length_ratio_min": 0.7,    # PT words / EN words
        "length_ratio_max": 2.0,
        "length_weight": 0.5,
        "known_weight": 3.0,        # heading already in the glossary
        "cognate_min": 0.75,
        "cognate_weight": 0.5,
        "official_score": 2.0,      # pair score for "official"; below: "proposed"
        "proposed_score": 0.5,      # below: not added (report only)
        # matching by content, any order (closed lists sorted alphabetically per language)
        "content_min_score": 1.0,
        "content_min_margin": 0.75,  # best - second best, in row and column
        "content_drift_weight": 10.0,
        "content_level_weight": 0.3,
        "tag_min_count": 2,          # "(Minor)" -> "(Menor)" learned from this many pairs
        "tag_min_share": 0.8,        # ...and this share of the pairs with that tag
        "composition_min_share": 0.5,  # "Dodge" covers half of "Improved Dodge"
        # terms of stat blocks and requirement lines (votes over aligned sections)
        "stat_labels": [],             # names that are only labels (not terms)
        "stat_min_votes": 4.0,         # official: at least this many votes...
        "stat_min_share": 0.8,         # ...this share of the votes of the EN name
        "stat_min_votes_proposed": 1.5,
        "stat_min_share_proposed": 0.5,
        "stat_rounds": 5,
        "stat_min_run": 3,             # values in the same order on both sides: vote by position              # rounds of voting (decided pairs leave the sections)
        "max_term_words": 8,
        "articles_en": ["the"],
        "articles_pt": ["o", "a", "os", "as"],
        # removed from the start of a heading before it becomes a term
        "title_prefix_pattern": r"^(cap[ií]tulo|chapter)\s+([\divxlc]+|\w+)\s*[:.\-–—]?\s+",
        "title_suffix_pattern": r"\s+(chapter|cap[ií]tulo)$",
        "classes": {                 # class by the nearest ancestor heading with the word
            "edge": ["Edges", "Vantagens"], "hindrance": ["Hindrances", "Complicações"],
            "power": ["Powers", "Poderes"], "skill": ["Skills", "Perícias"],
            "gear": ["Gear", "Equipamento"], "creature": ["Bestiary", "Bestiário"],
        },
    },
}


def resolve(cfg: dict) -> dict:
    out = copy.deepcopy(DEFAULTS)
    for section, values in (cfg.get("services") or {}).items():
        if section not in out:
            raise ConfigError(f"services.{section} does not exist (available: {', '.join(out)})")
        for key, value in values.items():
            if key not in out[section]:
                raise ConfigError(f"services.{section}.{key} does not exist")
            default = out[section][key]
            if isinstance(default, (int, float)) and not isinstance(value, (int, float)):
                raise ConfigError(f"services.{section}.{key} must be a number, got {value!r}")
            out[section][key] = value
    from .llm import PROVIDERS
    for key, value in out["llm"].items():
        if (value or key == "provider") and value not in PROVIDERS:
            raise ConfigError(f"services.llm.{key} must be one of {', '.join(PROVIDERS)}"
                              + ("" if key == "provider" else " or ''") + f", got {value!r}")
    return out
