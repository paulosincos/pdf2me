"""check_translation - final check of every translated segment.

The checks also run inside ``translate_model`` (to retry); here they run
again over everything (cache and direct translations included). Their
parameters live only here; ``check_params`` gives them to the other steps.
"""

from __future__ import annotations

from ...step import Step, register
from ...translate.checks import check


@register
class CheckTranslation(Step):
    name = "check_translation"
    phase = "post"
    description = ("Checks each translation (glossary terms, numbers and dice, marks, leftover "
                   "English, length); a failing one goes back to the English original with [REVIEW].")
    params = {
        "english_words": ["the", "of", "and", "with", "to", "is", "are", "your", "you", "this",
                          "that", "from", "into", "which"],
        "max_english_words": 3,     # this many common English words left = not translated
        "length_min_words": 12,     # shorter segments: length not checked
        # PT/EN characters. Official editions (README.md, "Glossary and translation"): median 1.12; per
        # paragraph p5 0.77, p95 1.54 (1334 pairs); per section p5 1.01, p95 1.24
        "length_ratio_min": 0.8,
        "length_ratio_max": 1.7,
    }
    requires = frozenset({"segments"})

    def run(self, ctx, doc):
        p = vars(self.p)
        bad = 0
        for s in ctx.data["segments"]:
            if s.translation is None or not s.protected:
                continue
            problems = check(s.protected, s.translation, s.hits, p)
            if problems:
                bad += 1
                s.attempt, s.translation, s.status = s.translation, None, "failed"
                s.notes = problems
                ctx.report.review(f"translation refused by the final check ({'; '.join(problems)}); "
                                  f"kept the original: '{s.text[:80]}'", page=s.page)
        ctx.report.add(f"final check: {bad} translations refused")
        return doc


def check_params(ctx) -> dict:
    """The parameters of check_translation in this run (defaults + config)."""
    p = dict(CheckTranslation.params)
    for item in ctx.config.get("steps", []):
        if item.get("name") == CheckTranslation.name:
            p.update(item.get("params", {}))
    return p
