"""Avaliação da tradução contra a edição oficial (TRANSLATION_PLAN.md §3, PDF2MD.md §5.27).

Compara o texto corrido de uma tradução feita pelo pacote (com --pages) com o
texto oficial em português, só nas seções que o alinhamento do glossário casou
por conteúdo (as edições diferem; o resto não é comparável). Títulos ficam de
fora (o glossário veio dos mesmos livros: seriam acerto garantido).

Uso:
    python ferramentas/avaliar_traducao.py PARES.json RÓTULO TRADUZIDO.pt.md A-B [--glossary G]

Métricas por seção e no total:
- chrF (n-gramas de caracteres, 1 a 6, beta = 2): semelhança com o oficial;
- base: chrF do inglês original contra o oficial (piso);
- termos: % das ocorrências de termos do glossário traduzidas como no glossário.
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
    ap.add_argument("--glossary", type=Path, default=Path("glossary/glossario.tsv"))
    ap.add_argument("--min-words", type=int, default=30)
    args = ap.parse_args(argv)
    p = DEFAULTS["glossary"]
    item = next((x for x in load_pairs(args.pairs) if x["label"] == args.label), None)
    if item is None:
        print(f"rótulo {args.label!r} não está em {args.pairs}")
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
        print(f"aviso: {len(in_range)} seções EN no intervalo, {len(translated)} na tradução; "
              "compara pelas que coincidem em ordem")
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
        print("nenhuma seção comparável no intervalo")
        return 1
    for name, c, base in rows:
        print(f"  {c:5.1%}  (base {base:5.1%})  {name}")
    mean = sum(r[1] for r in rows) / len(rows)
    base = sum(r[2] for r in rows) / len(rows)
    print(f"seções comparadas: {len(rows)}; chrF médio {mean:.1%} (inglês sem traduzir: {base:.1%}); "
          f"termos do glossário: {ok}/{hits} ({ok / hits:.0%})" if hits else
          f"seções comparadas: {len(rows)}; chrF médio {mean:.1%} (base {base:.1%})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
