"""Evaluates a translation against the official edition (README.md, "Translation").

Compares the running text of a translation made by the package (with --pages)
with the official Portuguese text, only on the sections the glossary alignment
matched by content (the editions differ; the rest is not comparable). Headings
are left out (the glossary came from the same books: they would be right by
construction).

Usage:
    python tools/evaluate_translation.py PAIRS.json LABEL TRANSLATED.pt.md A-B [--glossary G]

Metrics per section and in total:
- chrF (character n-grams, 1 to 6, beta = 2): similarity to the official text;
- base: chrF of the English original against the official text (floor);
- terms: % of glossary term occurrences translated as in the glossary.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pdf2md.glossary import table  # noqa: E402
from pdf2md.glossary.align import Scorer, align_books  # noqa: E402
from pdf2md.glossary.content import ContentMatcher  # noqa: E402
from pdf2md.glossary.extract import load_book, load_pairs  # noqa: E402
from pdf2md.glossary.sources import parse_sections  # noqa: E402
from pdf2md.services import DEFAULTS  # noqa: E402
from pdf2md.translate.lookup import Glossary, present  # noqa: E402


def chrf(hyp: str, ref: str, n: int = 6, beta: float = 2.0) -> float:
    hyp, ref = _norm(hyp), _norm(ref)
    precisions, recalls = [], []
    for k in range(1, n + 1):
        h = Counter(hyp[i:i + k] for i in range(len(hyp) - k + 1))
        r = Counter(ref[i:i + k] for i in range(len(ref) - k + 1))
        if not h or not r:
            continue
        common = sum((h & r).values())
        precisions.append(common / sum(h.values()))
        recalls.append(common / sum(r.values()))
    if not precisions:
        return 0.0
    p, r = sum(precisions) / len(precisions), sum(recalls) / len(recalls)
    if p + r == 0:
        return 0.0
    return (1 + beta ** 2) * p * r / (beta ** 2 * p + r)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pairs", type=Path)
    ap.add_argument("label")
    ap.add_argument("translated", type=Path)
    ap.add_argument("pages")
    ap.add_argument("--glossary", type=Path, default=Path("glossary/glossary.tsv"))
    ap.add_argument("--min-words", type=int, default=30)
    args = ap.parse_args(argv)
    p = DEFAULTS["glossary"]
    item = next((x for x in load_pairs(args.pairs) if x["label"] == args.label), None)
    if item is None:
        print(f"label {args.label!r} is not in {args.pairs}")
        return 2
    first, _, last = args.pages.partition("-")
    first, last = int(first), int(last or first)
    en = load_book(args.label, "en", item["en"], p)
    pt = load_book(args.label, "pt", item["pt"], p)
    scorer = Scorer(en.sections, pt.sections, p)
    pairs = align_books(en.sections, pt.sections, scorer, ContentMatcher(en.sections, pt.sections,
                                                                         scorer, p))
    translated = parse_sections(args.translated.read_text(encoding="utf-8"),
                                p["body_heading_prefixes"])
    in_range = [s for s in en.sections if s.page is not None and first <= s.page <= last]
    if len(in_range) != len(translated):
        # the translation keeps the headings: same sections, same order
        print(f"warning: {len(in_range)} EN sections in the range, {len(translated)} in the translation; "
              "comparing those that match in order")
    by_en = {s.index: t for s, t in zip(in_range, translated)}
    gl = Glossary(table.load(args.glossary))
    rows, hits, ok = [], 0, 0
    for pair in pairs:
        if pair.how != "content" or pair.en.index not in by_en:
            continue
        e, o, t = pair.en.body, pair.pt.body, by_en[pair.en.index].body
        if len(e.split()) < args.min_words or len(o.split()) < args.min_words:
            continue
        rows.append((pair.en.name, chrf(t, o), chrf(e, o)))
        for h in gl.find(e):
            if h.enforced and h.term.status != "keep":
                hits += 1
                ok += present(t, h.term.options() + [b for _, b in h.term.variant_pairs()])
    if not rows:
        print("no comparable section in the range")
        return 1
    for name, c, base in rows:
        print(f"  {c:5.1%}  (base {base:5.1%})  {name}")
    mean = sum(r[1] for r in rows) / len(rows)
    base = sum(r[2] for r in rows) / len(rows)
    print(f"sections compared: {len(rows)}; mean chrF {mean:.1%} (untranslated English: {base:.1%}); "
          f"glossary terms: {ok}/{hits} ({ok / hits:.0%})" if hits else
          f"sections compared: {len(rows)}; mean chrF {mean:.1%} (base {base:.1%})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
