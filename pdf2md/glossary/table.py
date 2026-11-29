"""The glossary file: one TSV, edited by hand and filled by the extractor.

Columns (header required, any order; missing columns are empty)::

    en  pt  variants  class  gender  status  confidence  source  note

``status``:

- manual (never changed by the extractor): ``reviewed`` (made or approved by
  hand; the default of a row without status), ``keep`` (do not translate:
  pt = en) and ``rejected`` (a wrong automatic pair; the extractor does not add
  it again and the translator ignores it);
- automatic (regenerated on every extractor run): ``official`` (high
  confidence), ``proposed`` (needs review) and ``divergent`` (more than one
  translation found: ``pt`` holds the options separated by `` | ``).

To fix an automatic row by hand, edit it and set the status to ``reviewed``.
Lines starting with ``#`` are comments. ``variants`` holds inflections as
``en=pt`` pairs separated by ``;`` (``Edges=Vantagens; Edge's=da Vantagem``).
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path

from ..text import normalize

COLUMNS = ("en", "pt", "variants", "class", "gender", "status", "confidence", "source", "note")
MANUAL = ("reviewed", "keep", "rejected")
AUTOMATIC = ("official", "proposed", "divergent")
STATUSES = MANUAL + AUTOMATIC
OPTION_SEP = " | "


@dataclass
class Term:
    en: str
    pt: str
    variants: str = ""
    cls: str = ""
    gender: str = ""
    status: str = "reviewed"
    confidence: float | None = None
    source: str = ""
    note: str = ""
    line: int = field(default=0, compare=False)   # line in the file (0 = new)

    @property
    def key(self) -> str:
        return term_key(self.en)

    @property
    def manual(self) -> bool:
        return self.status in MANUAL

    def options(self) -> list[str]:
        """The translations: one, or the options of a divergent row."""
        return [o.strip() for o in self.pt.split(OPTION_SEP.strip()) if o.strip()]

    def variant_pairs(self) -> list[tuple[str, str]]:
        out = []
        for item in self.variants.split(";"):
            en, sep, pt = item.partition("=")
            if sep and en.strip() and pt.strip():
                out.append((en.strip(), pt.strip()))
        return out


def term_key(en: str) -> str:
    return normalize(en)


class GlossaryError(ValueError):
    pass


def load(path: Path) -> list[Term]:
    """Reads the TSV. Tolerates rows edited by hand: missing columns, spaces,
    empty lines, ``#`` comments. Unknown status or bad confidence is an error
    (with the line), never silently ignored."""
    path = Path(path)
    if not path.is_file():
        return []
    text = path.read_text(encoding="utf-8-sig")
    rows = [(n, line) for n, line in enumerate(text.splitlines(), 1)
            if line.strip() and not line.lstrip().startswith("#")]
    if not rows:
        return []
    header = [h.strip().lower() for h in rows[0][1].split("\t")]
    unknown = [h for h in header if h and h not in COLUMNS]
    if "en" not in header or "pt" not in header or unknown:
        raise GlossaryError(f"{path.name}: cabeçalho deve ter as colunas en e pt "
                            f"(conhecidas: {', '.join(COLUMNS)}); desconhecidas: {unknown}")
    out = []
    for n, line in rows[1:]:
        cells = [c.strip() for c in line.split("\t")]
        values = dict(zip(header, cells))
        en, pt = values.get("en", ""), values.get("pt", "")
        if not en:
            raise GlossaryError(f"{path.name}, linha {n}: coluna en vazia")
        status = values.get("status", "").lower() or "reviewed"
        if status not in STATUSES:
            raise GlossaryError(f"{path.name}, linha {n}: status {status!r} desconhecido "
                                f"(use {', '.join(STATUSES)})")
        if status == "keep" and not pt:
            pt = en
        if not pt and status != "rejected":
            raise GlossaryError(f"{path.name}, linha {n}: coluna pt vazia")
        conf = values.get("confidence", "")
        try:
            confidence = float(conf.replace(",", ".")) if conf else None
        except ValueError:
            raise GlossaryError(f"{path.name}, linha {n}: confiança {conf!r} não é número") from None
        out.append(Term(en=en, pt=pt, variants=values.get("variants", ""),
                        cls=values.get("class", ""), gender=values.get("gender", ""),
                        status=status, confidence=confidence, source=values.get("source", ""),
                        note=values.get("note", ""), line=n))
    return out


def dumps(terms: list[Term]) -> str:
    buf = io.StringIO()
    buf.write("\t".join(COLUMNS) + "\n")
    for t in sort_terms(terms):
        conf = "" if t.confidence is None else f"{t.confidence:.2f}"
        cells = (t.en, t.pt, t.variants, t.cls, t.gender, t.status, conf, t.source, t.note)
        buf.write("\t".join(c.replace("\t", " ").replace("\n", " ") for c in cells) + "\n")
    return buf.getvalue()


def save(path: Path, terms: list[Term]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dumps(terms), encoding="utf-8")


def sort_terms(terms: list[Term]) -> list[Term]:
    return sorted(terms, key=lambda t: (t.cls or "~", t.key, t.pt))


def duplicates(terms: list[Term]) -> list[list[Term]]:
    """Groups of rows with the same ``en`` key (a hand-made file may have them)."""
    groups: dict[str, list[Term]] = {}
    for t in terms:
        groups.setdefault(t.key, []).append(t)
    return [g for g in groups.values() if len(g) > 1]


def merge(existing: list[Term], found: list[Term], report=None) -> list[Term]:
    """New file content: manual rows of ``existing`` as they are, plus the
    automatic rows regenerated from ``found`` (the old automatic rows are
    dropped). A found pair whose ``en`` already has a manual row is not added;
    if its translation differs, it goes to the report for review.

    ``found`` may have the same ``en`` more than once (several books or several
    places): equal translations are joined (highest confidence, sources
    joined); different ones become one ``divergent`` row with all options."""
    manual = [t for t in existing if t.manual]
    by_key = {t.key: t for t in manual}
    grouped: dict[str, list[Term]] = {}
    for t in found:
        grouped.setdefault(t.key, []).append(t)
    out = list(manual)
    for key, group in grouped.items():
        term = _join(group)
        old = by_key.get(key)
        if old is not None:
            if old.status != "rejected" and report is not None and not _same_options(old, term):
                report.review(f"glossário: '{old.en}' está como '{old.pt}' ({old.status}, linha "
                              f"{old.line}), mas o extrator achou '{term.pt}' ({term.source})")
            continue
        out.append(term)
    return out


def _same_options(a: Term, b: Term) -> bool:
    na = {normalize(o) for o in a.options()}
    return all(normalize(o) in na for o in b.options())


def _join(group: list[Term]) -> Term:
    """One row for the same ``en``. If any of them is ``official``, the
    ``proposed`` ones with another translation do not make it divergent (they
    are weaker evidence, often a pair by position): they go to the note."""
    if len(group) == 1:
        return group[0]
    official = [t for t in group if t.status == "official"]
    if official:
        strong = {normalize(o.pt) for o in official}
        weak = sorted({t.pt for t in group if normalize(t.pt) not in strong})
        joined = _join_options([t for t in group if normalize(t.pt) in strong])
        if weak:
            joined.note = "; ".join(x for x in (joined.note, "também proposto: " + ", ".join(weak)) if x)
        return joined
    return _join_options(group)


WEAK_NOTES = {"par pela ordem": 0, "par por eliminação": 1}


def evidence(t: Term) -> int:
    """How strong the evidence of an automatic row is: official 3, proposed by
    content or votes 2, by elimination 1, by position only 0."""
    if t.status == "official":
        return 3
    for note, value in WEAK_NOTES.items():
        if note in t.note:
            return value
    return 2


def _join_options(group: list[Term]) -> Term:
    if len(group) == 1:
        return group[0]
    options: dict[str, list[Term]] = {}
    for t in group:
        options.setdefault(normalize(t.pt), []).append(t)
    sources = "; ".join(dict.fromkeys(s for t in group for s in t.source.split("; ") if s))
    classes = ", ".join(dict.fromkeys(t.cls for t in group if t.cls))
    best = max(group, key=lambda t: t.confidence or 0)
    if len(options) == 1:
        statuses = {t.status for t in group}
        status = "official" if "official" in statuses else best.status
        return Term(en=best.en, pt=best.pt, variants=best.variants, cls=classes or best.cls,
                    gender=best.gender, status=status, confidence=best.confidence,
                    source=sources, note=best.note)
    # one option with strictly stronger evidence than all the others wins (as
    # proposed); the others go to the note. Otherwise: divergent.
    strength = {k: max(evidence(t) for t in ts) for k, ts in options.items()}
    top = max(strength.values())
    winners = [k for k, v in strength.items() if v == top]
    if len(winners) == 1:
        win = options[winners[0]]
        lead = max(win, key=lambda t: t.confidence or 0)
        others = sorted({t.pt for k, ts in options.items() if k != winners[0] for t in ts})
        return Term(en=lead.en, pt=lead.pt, variants=lead.variants, cls=classes or lead.cls,
                    gender=lead.gender, status="proposed", confidence=lead.confidence,
                    source=sources, note="; ".join(x for x in (lead.note, "evidência mais fraca para: "
                                                               + ", ".join(others)) if x))
    # most frequent option first
    ranked = sorted(options.values(), key=lambda ts: (-len(ts), -max(t.confidence or 0 for t in ts)))
    return Term(en=best.en, pt=OPTION_SEP.join(ts[0].pt for ts in ranked), cls=classes or best.cls,
                status="divergent", confidence=min(t.confidence or 0 for t in group),
                source=sources, note="traduções diferentes entre livros/trechos")


__all__ = ["COLUMNS", "MANUAL", "AUTOMATIC", "STATUSES", "Term", "GlossaryError", "load",
           "dumps", "save", "merge", "duplicates", "term_key", "sort_terms"]
