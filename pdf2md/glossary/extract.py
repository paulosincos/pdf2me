"""The ``glossary`` command: official terms from pairs of editions (EN x PT).

Input: a JSON file with the pairs of books, both already converted by pdf2md::

    {"pairs": [{"label": "SWADE",
                "en": {"md": "...SWADE.md", "pdf": "...SWADE.pdf", "offset": 1},
                "pt": {"md": "...Edição Aventura.md", "pdf": "....pdf", "offset": "auto"}}]}

Relative paths are relative to the JSON file. Output: the glossary TSV (manual
rows kept, automatic rows regenerated from all pairs) and its report.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from ..report import Report
from ..text import normalize
from . import stats, table
from .align import Pair, Scorer, align_books, confidence
from .content import ContentMatcher, split_tag
from .sources import SMALL_WORDS, Section, parse_sections, recase

# punctuation inside a heading: sentence ("Notes: 5 meals; keeps...") but not
# an abbreviation ("Mr. Fix It", "Support Vs. Test")
RE_SENTENCE = re.compile(r"(\w{4,}[.;!?]|[:;])\s+\S")
RE_EXAMPLE = re.compile(r"^(example|exemplo)s?\b", re.IGNORECASE)


@dataclass
class Book:
    label: str
    lang: str
    md: Path
    pdf: Path
    offset: int
    sections: list[Section]


def load_pairs(path: Path) -> list[dict]:
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    pairs = data.get("pairs") if isinstance(data, dict) else None
    if not pairs:
        raise table.GlossaryError(f"{path.name}: esperado {{\"pairs\": [...]}}")
    base = path.parent
    out = []
    for k, item in enumerate(pairs, 1):
        try:
            label = item["label"]
            sides = {lang: dict(item[lang]) for lang in ("en", "pt")}
        except (KeyError, TypeError):
            raise table.GlossaryError(f"{path.name}: par {k} precisa de label, en e pt") from None
        for lang, side in sides.items():
            for key in ("md", "pdf"):
                if key not in side:
                    raise table.GlossaryError(f"{path.name}: par {label!r}, {lang}: falta '{key}'")
                p = Path(side[key])
                side[key] = p if p.is_absolute() else (base / p)
                if not side[key].is_file():
                    raise FileNotFoundError(f"par {label!r}, {lang}: arquivo não encontrado: {side[key]}")
            side.setdefault("offset", "auto")
        out.append({"label": label, **sides})
    return out


def _offset(pdf: Path, value) -> int:
    if str(value) != "auto":
        return int(value)
    from pypdf import PdfReader
    from ..pdf.offset import estimate_offset
    est = estimate_offset(PdfReader(str(pdf)))
    if not est:
        raise table.GlossaryError(f"offset automático não encontrou números de página em {pdf.name}; "
                         "informe 'offset' no arquivo de pares")
    return est["offset"]


def load_book(label: str, lang: str, side: dict, p: dict) -> Book:
    from pypdf import PdfReader
    from ..pdf.bookmarks import read_bookmarks
    text = side["md"].read_text(encoding="utf-8")
    offset = _offset(side["pdf"], side["offset"])
    sections = parse_sections(text, p["body_heading_prefixes"])
    recase(sections, read_bookmarks(PdfReader(str(side["pdf"]))), offset, text, lang,
           p["recase_max_page_distance"])
    return Book(label, lang, side["md"], side["pdf"], offset, sections)


# an icon printed before a heading and read as a lowercase letter ("cDevil Bat
# King", "c Hangin' Judge": the Wild Card icon of Deadlands EN)
RE_ICON_LETTER = re.compile(r"^[b-df-hj-np-z]\s?(?=[A-Z])")   # not a, e, i, o: words


def clean_title(title: str, prefix_pattern: str = "", suffix_pattern: str = "",
                capitalize: bool = True) -> str:
    """Heading as a glossary term: no list marks, stars, Markdown escapes (a
    backslash before a character or at the end), step numbers ("3.
    Attributes"), icon letters, chapter prefix ("Capítulo Cinco: Poderes") or
    suffix ("Setting Rules Chapter"), trailing colon, spaces around "/".
    ``capitalize``: first letter upper (EN only: a PT heading in lowercase is
    a cut heading, "de Liderança", and must stay visible to ``term_problem``)."""
    title = re.sub(r"\\(\S)", r"\1", title)
    title = re.sub(r"\\+(\s|$)", r"\1", title)
    title = re.sub(r"\s*/\s*", "/", title)
    title = re.sub(r"^[\s*•·\-–—#]+", "", title)
    title = re.sub(r"^\d{1,2}[.)]\s+", "", title)
    title = RE_ICON_LETTER.sub("", title)
    if prefix_pattern:
        title = re.sub(prefix_pattern, "", title, flags=re.IGNORECASE)
    if suffix_pattern:
        title = re.sub(suffix_pattern, "", title, flags=re.IGNORECASE)
    title = re.sub(r"\s{2,}", " ", title.strip().rstrip(":").strip())
    return title[:1].upper() + title[1:] if capitalize else title


def term_problem(title: str, lang: str, p: dict) -> str | None:
    """Why a heading is not a glossary term (None = it is)."""
    if not title:
        return "vazio"
    words = title.split()
    if len(words) > p["max_term_words"]:
        return "longo demais"
    if RE_SENTENCE.search(title):
        return "parece frase"
    if RE_EXAMPLE.match(title):
        return "exemplo"
    if not any(c.isalpha() for c in title):
        return "sem letras"
    if sum(1 for w in words if len(w) == 1 and w.isalpha() and w.lower() not in ("a", "e", "o", "i"))\
            >= 2:
        return "letras soltas (ícone lido como texto?)"
    if lang == "pt" and title[0].islower():
        return "começa em minúscula (título incompleto?)"
    if len(words) > 1 and words[-1].lower() in SMALL_WORDS.get(lang, ()):
        return "termina em preposição/artigo (título cortado?)"
    return None


def same_number(en: str, pt: str) -> bool:
    """Both last words plural (ending in s) or both not."""
    we, wp = en.split(), pt.split()
    if not we or not wp:
        return True
    return we[-1].lower().endswith("s") == wp[-1].lower().endswith("s")


def strip_articles(en: str, pt: str, p: dict) -> tuple[str, str]:
    """"The Agency" = "A Agência" -> "Agency" = "Agência": in Portuguese the
    article joins the preposition ("da Agência", "pela Agência"), so a term
    with it would never be found in a translation. Only when both sides have
    one and something is left."""
    we, wp = en.split(), pt.split()
    if len(we) > 1 and len(wp) > 1 and we[0].lower() in p["articles_en"] \
            and wp[0].lower() in p["articles_pt"]:
        en, pt = " ".join(we[1:]), " ".join(wp[1:])
        return en[:1].upper() + en[1:], pt[:1].upper() + pt[1:]
    return en, pt


def section_class(sec: Section, sections: list[Section], classes: dict) -> str:
    """Class by the nearest ancestor heading with a class keyword ("Combat
    Edges" -> edge)."""
    k = sec.parent
    seen = 0
    while k is not None and seen < 10:
        name = normalize(sections[k].name)
        for cls, words in classes.items():
            if any(normalize(w) in name.split() or name.endswith(normalize(w)) for w in words):
                return cls
        k = sections[k].parent
        seen += 1
    return "heading"


def status_of(pair: Pair, p: dict) -> str | None:
    if pair.how == "content":
        return "official" if pair.score >= p["official_score"] else "proposed"
    if pair.score >= p["proposed_score"]:
        return "proposed"
    return None


def terms_from_pair(pair: Pair, label: str, en_book: Book, pt_book: Book, p: dict,
                    report: Report) -> list[table.Term]:
    status = status_of(pair, p)
    if status is None:
        return []
    en_title = clean_title(pair.en.name, p["title_prefix_pattern"], p["title_suffix_pattern"])
    pt_title = clean_title(pair.pt.name, p["title_prefix_pattern"], p["title_suffix_pattern"],
                           capitalize=False)
    for title, lang in ((en_title, "en"), (pt_title, "pt")):
        why = term_problem(title, lang, p)
        if why:
            report.add(f"{label}: par '{en_title}' = '{pt_title}' não entra no glossário ({why})")
            return []
    base_en, tag_en = split_tag(en_title)
    base_pt, tag_pt = split_tag(pt_title)
    if tag_en and tag_pt and base_en and base_pt:
        en_title, pt_title = base_en, base_pt
    en_title, pt_title = strip_articles(en_title, pt_title, p)
    cls = section_class(pair.en, en_book.sections, p["classes"])
    src = f"{label}: EN p.{pair.en.page} / PT p.{pair.pt.page}"
    note = {"content": "", "elimination": "par por eliminação", "sequence": "par pela ordem"}[pair.how]
    if status == "official" and not same_number(en_title, pt_title):
        # "Android" = "Androides": the PT heading names the section in the plural;
        # the term would come out wrong in the singular
        status, note = "proposed", "singular/plural diferentes nos títulos"
    out = [table.Term(en=en_title, pt=pt_title, cls=cls, status=status,
                      confidence=round(confidence(pair.score, p), 2), source=src, note=note)]
    # "Growth/Shrink" = "Crescimento/Encolhimento": each part, same order
    parts_en, parts_pt = en_title.split("/"), pt_title.split("/")
    if len(parts_en) == len(parts_pt) > 1:
        for a, b in zip(parts_en, parts_pt):
            a, b = a.strip(), b.strip()
            if a and b:
                out.append(table.Term(en=a, pt=b[0].upper() + b[1:], cls=cls, status="proposed",
                                      confidence=out[0].confidence, source=src,
                                      note=f"parte de '{en_title}'"))
    return out


def terms_from_tags(matcher: ContentMatcher, label: str, p: dict) -> list[table.Term]:
    """Tags learned from list items ("(Smarts)" = "(Astúcia)", "(Minor)" = "(Menor)")."""
    out = []
    for en, counts in matcher.tags.items():
        total = sum(counts.values())
        pt, n = counts.most_common(1)[0]
        if n < p["tag_min_count"] or n < p["tag_min_share"] * total:
            continue
        if not any(c.isalpha() for c in en + pt):      # "(+1)": a cost, not a term
            continue
        out.append(table.Term(en=matcher.spelling.get(en, en), pt=matcher.spelling.get(pt, pt),
                              cls="tag", status="proposed",
                              confidence=round(n / total, 2),
                              source=f"{label}: {n} de {total} itens com marca",
                              note="marca entre parênteses aprendida"))
    return out


def known_from(terms: list[table.Term]) -> dict[str, set[str]]:
    known: dict[str, set[str]] = {}
    for t in terms:
        if t.status in ("reviewed", "keep"):
            known.setdefault(t.key, set()).update(normalize(o) for o in t.options())
    return known


def extract(pairs_file: Path, out_tsv: Path, p: dict) -> tuple[list[table.Term], Report]:
    report = Report()
    report.current_step = "glossary"
    existing = table.load(out_tsv)
    for group in table.duplicates(existing):
        report.review("glossário: linhas repetidas para '" + group[0].en + "' (linhas "
                      + ", ".join(str(t.line) for t in group) + ")")
    known = known_from(existing)
    found: list[table.Term] = []
    for item in load_pairs(pairs_file):
        label = item["label"]
        print(f"[{label}] lendo os livros...", flush=True)
        en = load_book(label, "en", item["en"], p)
        pt = load_book(label, "pt", item["pt"], p)
        print(f"[{label}] {len(en.sections)} seções EN, {len(pt.sections)} PT; alinhando...", flush=True)
        scorer = Scorer(en.sections, pt.sections, p, known)
        matcher = ContentMatcher(en.sections, pt.sections, scorer, p)
        pairs = align_books(en.sections, pt.sections, scorer, matcher)
        by_how = Counter(x.how for x in pairs if x.matched)
        terms = []
        for pair in pairs:
            if pair.matched:
                terms.extend(terms_from_pair(pair, label, en, pt, p, report))
        terms.extend(terms_from_tags(matcher, label, p))
        votes, spelling, decided, labels = stats.vote(pairs, p)
        terms.extend(stats.terms_from_votes(votes, spelling, decided, labels, label, p))
        for pair in matcher.dropped:
            report.review(f"{label}: par desfeito na verificação final: '{pair.en.name}' (EN p."
                          f"{pair.en.page}) = '{pair.pt.name}' (PT p.{pair.pt.page}); {pair.detail}")
        st = Counter(t.status for t in terms)
        only_en = sum(1 for x in pairs if x.pt is None)
        only_pt = sum(1 for x in pairs if x.en is None)
        report.add(f"{label}: {len(en.sections)} seções EN, {len(pt.sections)} PT; pares por conteúdo "
                   f"{by_how['content']}, por eliminação {by_how['elimination']}, pela ordem "
                   f"{by_how['sequence']}; sem par: {only_en} EN, {only_pt} PT; termos: "
                   f"{st['official']} official, {st['proposed']} proposed")
        print(f"[{label}] {by_how['content']} pares por conteúdo; {st['official']} termos official, "
              f"{st['proposed']} proposed", flush=True)
        found.extend(terms)
    merged = table.merge(existing, found, report)
    for t in merged:
        if t.status == "divergent":
            report.review(f"glossário: '{t.en}' tem traduções diferentes: {t.pt} ({t.source})")
    return merged, report


def run(pairs_file: Path, out_tsv: Path, p: dict) -> int:
    merged, report = extract(pairs_file, out_tsv, p)
    table.save(out_tsv, merged)
    txt, _ = report.write(out_tsv.with_suffix(""), "all")
    st = Counter(t.status for t in merged)
    print(f"Glossário salvo em: {out_tsv} ({len(merged)} termos: "
          + ", ".join(f"{n} {s}" for s, n in sorted(st.items())) + ")")
    print(f"Relatório: {txt} ({report.review_count} para revisar)")
    return 0


__all__ = ["extract", "run", "load_pairs", "term_problem", "clean_title", "section_class"]
