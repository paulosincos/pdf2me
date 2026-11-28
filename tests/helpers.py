"""Shared test helpers. Reference books and golden outputs are copyrighted
text and stay out of git (tests/reference/, tests/golden/); tests that need
them are skipped when they are missing."""

from __future__ import annotations

import os
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REFERENCE = ROOT / "tests" / "reference"   # inputs: Markdown of the ORIGINAL conversion (converter.py)
GOLDEN = ROOT / "tests" / "golden"         # expected outputs (see tests/update_golden.py)
PDFS = ROOT / "exemplos_pdfs"

BOOKS = [  # reference markdown, PDF, offset
    ("Savage Worlds - Edição Aventura.original.md",
     "Savage Worlds - Edição Aventura (Revisada) (v3_26.06.16).pdf", 2),
    ("Deadlands - Livro de Regras.original.md", "Deadlands - Livro de Regras (SWADE) (+).pdf", 2),
    ("Deadlands - Compêndio.original.md", "Deadlands - Compêndio (SWADE) (+).pdf", 2),
    ("Deadlands - Hell on the High Plains.original.md", "Deadlands - Hell on the High Plains.pdf", 2),
]

# fake Docling cases: (key, PDF, first page, last page)
FAKE_CASES = [
    ("livro_de_regras", "Deadlands - Livro de Regras (SWADE) (+).pdf", 9, 12),
    ("savage_worlds", "Savage Worlds - Edição Aventura (Revisada) (v3_26.06.16).pdf", 36, 39),
    ("hell_on_the_high_plains", "Deadlands - Hell on the High Plains.pdf", 9, 12),
]
if os.environ.get("PDF2MD_FAKE_CASE"):          # 0|1|2: only one case (each ~1 min)
    FAKE_CASES = [FAKE_CASES[int(os.environ["PDF2MD_FAKE_CASE"])]]


def reference_books():
    found = [(REFERENCE / md, PDFS / pdf, off) for md, pdf, off in BOOKS
             if (REFERENCE / md).is_file() and (PDFS / pdf).is_file()]
    if not found:
        raise unittest.SkipTest("livros de referência ou PDFs ausentes (tests/reference/, exemplos_pdfs/)")
    return found


def golden(*parts) -> Path:
    path = GOLDEN.joinpath(*parts)
    if not path.is_file():
        raise unittest.SkipTest(f"saída de referência ausente: {path.relative_to(ROOT)}")
    return path
