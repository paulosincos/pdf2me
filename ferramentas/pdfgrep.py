"""Busca no texto do PDF (pypdf): python pdfgrep.py sw|lr|comp "regex" [contexto_caracteres]"""
import re
import sys
from pathlib import Path

from pypdf import PdfReader

sys.stdout.reconfigure(encoding="utf-8")
V = Path(__file__).resolve().parent.parent / "exemplos_pdfs"
PDFS = {"sw": "Savage Worlds - Edição Aventura (Revisada) (v3_26.06.16).pdf",
        "lr": "Deadlands - Livro de Regras (SWADE) (+).pdf",
        "comp": "Deadlands - Compêndio (SWADE) (+).pdf"}
# cache com texto integral do livro: fica em saida_livros/ (fora do git)
cache = Path(__file__).parent.parent / "saida_livros" / f"_texto_{sys.argv[1]}.txt"
if cache.exists():
    paginas = cache.read_text(encoding="utf-8").split("\f")
else:
    r = PdfReader(str(V / PDFS[sys.argv[1]]))
    paginas = [(p.extract_text() or "") for p in r.pages]
    cache.write_text("\f".join(paginas), encoding="utf-8")
ctx = int(sys.argv[3]) if len(sys.argv) > 3 else 300
for i, t in enumerate(paginas):
    plano = re.sub(r"\s+", " ", t)
    for m in re.finditer(sys.argv[2], plano, re.I):
        print(f"--- PDF {i + 1} (livro {i - 1}): ...{plano[max(0, m.start() - ctx // 3):m.end() + ctx]}...")
