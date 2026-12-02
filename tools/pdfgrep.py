"""Search the PDF text (pypdf): python tools/pdfgrep.py sw|lr|comp "regex" [context_chars]"""
import re
import sys
from pathlib import Path

from pypdf import PdfReader

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
PDF_DIR = ROOT / "sample_pdfs"
PDFS = {"sw": "Savage Worlds - Edição Aventura (Revisada) (v3_26.06.16).pdf",
        "lr": "Deadlands - Livro de Regras (SWADE) (+).pdf",
        "comp": "Deadlands - Compêndio (SWADE) (+).pdf"}
# cache with the full book text: kept in book_outputs/ (outside git)
cache = ROOT / "book_outputs" / f"_text_{sys.argv[1]}.txt"
if cache.exists():
    pages = cache.read_text(encoding="utf-8").split("\f")
else:
    r = PdfReader(str(PDF_DIR / PDFS[sys.argv[1]]))
    pages = [(p.extract_text() or "") for p in r.pages]
    cache.write_text("\f".join(pages), encoding="utf-8")
ctx = int(sys.argv[3]) if len(sys.argv) > 3 else 300
for i, t in enumerate(pages):
    flat = re.sub(r"\s+", " ", t)
    for m in re.finditer(sys.argv[2], flat, re.I):
        print(f"--- PDF {i + 1} (book {i - 1}): ...{flat[max(0, m.start() - ctx // 3):m.end() + ctx]}...")
