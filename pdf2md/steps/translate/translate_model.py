"""translate_model - the remaining segments, in batches, by the model (services.llm.translate)."""

from __future__ import annotations

import time
from pathlib import Path

from ...step import Step, register
from ...translate import cache as cache_mod
from ...translate.checks import check
from ...translate.model import PROMPT_VERSION, SYSTEM, build_prompt, max_tokens_for, parse_answer
from .check_translation import check_params


@register
class TranslateModel(Step):
    name = "translate_model"
    phase = "post"
    description = ("Translates the remaining segments with the model, in batches of the same section, "
                   "with the batch glossary; checks each one and retries pointing out the problem.")
    params = {
        "batch_words": 300,
        "batch_items": 20,
        "retries": 1,               # new tries of a segment that failed the checks
        "temperature": 0.0,
        "seed": 1,
        "reasoning_effort": "none",  # "" = do not send (models without "thinking")
        "context_chars": 600,        # previous translated text sent as context
        "cache_dir": ".translation_cache",  # "" = no cache
        "progress_every": 10,        # batches between progress lines
    }
    requires = frozenset({"segments"})
    uses = frozenset({"glossary"})

    def run(self, ctx, doc):
        segs = [s for s in ctx.data["segments"] if s.protected and s.translation is None]
        if not segs:
            return doc
        model = ctx.llm("translate")
        model.check()
        checks = check_params(ctx)
        cache = cache_mod.Cache(self._cache_path(ctx, model.cache_name))
        batches = self._batches(segs)
        stats = {"cache": 0, "model": 0, "failed": 0}
        previous = ""
        t0 = time.time()
        for n, batch in enumerate(batches, 1):
            todo = []
            for s in batch:
                hit = cache.get(self._key(model.cache_name, s))
                if hit is not None and not check(s.protected, hit, s.hits, checks):
                    s.translation, s.status = hit, "cache"
                    stats["cache"] += 1
                else:
                    todo.append(s)
            if todo:
                self._translate(ctx, model, todo, previous, checks, cache, stats)
            done = [s.translation for s in batch if s.translation]
            if done:
                previous = done[-1][-self.p.context_chars:]
            if self.p.progress_every and (n % self.p.progress_every == 0 or n == len(batches)):
                spent = time.time() - t0
                eta = spent / n * (len(batches) - n)
                print(f"Translation: batch {n}/{len(batches)}; {stats['model']} by the model, "
                      f"{stats['cache']} from cache, {stats['failed']} refused; "
                      f"~{eta / 60:.0f} min left", flush=True)
        ctx.report.add(f"model {model.cache_name}: {stats['model']} segments translated, "
                       f"{stats['cache']} from cache, {stats['failed']} refused (kept in English)")
        return doc

    # -- helpers ---------------------------------------------------------------
    def _cache_path(self, ctx, model: str) -> Path | None:
        if not self.p.cache_dir:
            return None
        name = Path(ctx.data.get("source_name") or "documento").stem
        safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in model)
        return Path(self.p.cache_dir) / name / f"{safe}.jsonl"

    @staticmethod
    def _glossary(segments) -> list[tuple[str, str, str]]:
        out = set()
        for s in segments:
            for h in s.hits:
                pt = h.term.en if h.term.status == "keep" else h.term.pt
                out.add((h.term.en, pt, h.term.status))
        return sorted(out)

    def _key(self, model: str, s) -> str:
        return cache_mod.key(model, PROMPT_VERSION, s.protected, self._glossary([s]))

    def _batches(self, segs):
        """Consecutive segments of the same section, up to batch_words/batch_items;
        a heading opens a new batch (it goes with its section)."""
        out, cur, words = [], [], 0
        for s in segs:
            w = len(s.protected.split())
            new_section = s.kind == "heading" or (cur and s.section != cur[-1].section)
            if cur and (new_section or words + w > self.p.batch_words
                        or len(cur) >= self.p.batch_items):
                out.append(cur)
                cur, words = [], 0
            cur.append(s)
            words += w
        if cur:
            out.append(cur)
        return out

    def _call(self, model, items, section, previous, glossary, problems=None):
        prompt = build_prompt(items, section, previous, glossary, problems)
        answer = model.chat(prompt, max_tokens=max_tokens_for(items), temperature=self.p.temperature,
                             seed=self.p.seed, system=SYSTEM,
                             reasoning_effort=self.p.reasoning_effort or None)
        return parse_answer(answer, len(items))

    def _translate(self, ctx, model, todo, previous, checks, cache, stats):
        section = todo[0].section
        try:
            out = self._call(model, [s.protected for s in todo], section, previous,
                             self._glossary(todo))
        except Exception as error:      # model down/timeout: this batch stays in English
            out = None
            ctx.report.review(f"the model did not answer ({error}); {len(todo)} segments kept "
                              f"in English", page=todo[0].page)
        if out is None:                 # bad answer for the batch: one by one
            out = [None] * len(todo)
        for s, tr in zip(todo, out):
            problems = check(s.protected, tr, s.hits, checks) if tr is not None else ["no answer"]
            tries = 0
            while problems and tries < self.p.retries:
                tries += 1
                try:
                    one = self._call(model, [s.protected], s.section, previous,
                                     self._glossary([s]), problems if tr is not None else None)
                except Exception:
                    one = None
                if one is not None:
                    tr = one[0]
                    problems = check(s.protected, tr, s.hits, checks)
            if problems:
                s.attempt, s.status, s.notes = tr or "", "failed", problems
                stats["failed"] += 1
                ctx.report.review(f"translation refused ({'; '.join(problems)}); kept the original: "
                                  f"'{s.text[:80]}'" + (f" | attempt: '{tr[:80]}'" if tr else ""),
                                  page=s.page)
            else:
                s.translation, s.status = tr, "model"
                stats["model"] += 1
                cache.put(self._key(model.cache_name, s), tr)
