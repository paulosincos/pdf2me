"""Real conversion (Docling + Ollama) of the test excerpts with the package.
Slow: 1 to 5 minutes per excerpt; one at a time (local Ollama runs one request
at a time). Run on the machine that has Docling and Ollama:

    .\\venv\\Scripts\\python.exe -m tests.excerpts             # all excerpts
    .\\venv\\Scripts\\python.exe -m tests.excerpts numenera    # those matching the text
    .\\venv\\Scripts\\python.exe -m tests.excerpts --images ocr

Each run writes to a new folder tests/runs/excerpts_YYYYMMDD-HHMMSS/ and
prints what to look at in each excerpt.
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PDFS = ROOT / "exemplos_pdfs"

EXCERPTS = [  # (PDF in exemplos_pdfs/, offset, PDF pages, what to look at)
    ("Savage Worlds - Edição Aventura (Revisada) (v3_26.06.16).pdf", 2, "21-24",
     "tabelas de habilidades raciais: Construto = 8, Volumoso = -2"),
    ("Savage Worlds - Edição Aventura (Revisada) (v3_26.06.16).pdf", 2, "36-41",
     "3 quadros (Mudanças de Perícias, Modificadores Abrangentes, Reações); nenhuma sombra recuperada"),
    ("Deadlands - Livro de Regras (SWADE) (+).pdf", 2, "9-16",
     "4 quadros; recuperadas: casa assombrada (pág. 12) e ilustrações reais, sem couro/moldura"),
    ("Deadlands - Livro de Regras (SWADE) (+).pdf", 2, "19-19",
     "título 'ARQUÉTIPOS DO VELHO OESTE' inteiro (não 'ARQUÉTIPOS DO')"),
    ("Deadlands - Hell on the High Plains.pdf", 2, "9-16",
     "cabeçalho do capítulo Colorado (recorte) + soldado (original limpa); 0 marcadores vazios"),
    ("Tormenta 20 - Jogo do Ano.pdf", 6, "18-28",
     "sem marcadores; '# Construção de personagem'; nenhum quadro (página do Elfo)"),
    ("Tormenta 20 - Jogo do Ano.pdf", 6, "145-152", "tabelas de equipamento; linhas de seção em negrito"),
    ("Tormenta 20 - Jogo do Ano.pdf", 6, "286-294", "'# Ameaças'; atributos 'For 5, Des 4...' como texto"),
    ("Numenera - Descoberta.pdf", 1, "22-30", "Parte 2 em '#'"),
    ("Numenera - Descoberta.pdf", 1, "94-101", "8 tabelas de equipamento"),
    ("Numenera - Descoberta.pdf", 1, "222-230", "criaturas reconhecidas pelos marcadores (ABYKOS 4 (12))"),
    ("Numenera - Descoberta.pdf", 1, "273-278", "aviso de tabela desalinhada na Lista de Cifras"),
]

SUMMARY = ("Ilustrações:", "Imagens não detectadas", "Quadros flutuantes", "Relatório:", "Aviso",
           "Erro", "Traceback", "Error")


def run_package(pdf, offset, pages, out_dir, extra=()):
    cmd = [sys.executable, "-m", "pdf2md", "convert", str(PDFS / pdf), "-o", str(out_dir),
           "--offset", str(offset), "--pages", pages, "--report", "all", *extra]
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                          errors="replace")


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    extra = []
    if "--images" in args:
        k = args.index("--images")
        extra = ["--images", args[k + 1]]
        del args[k:k + 2]
    text_filter = " ".join(args).lower()
    out = ROOT / "tests" / "runs" / time.strftime("excerpts_%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    for pdf, offset, pages, expect in EXCERPTS:
        if text_filter and text_filter not in pdf.lower():
            continue
        print(f"===== {pdf}  PDF {pages}\n      esperado: {expect}", flush=True)
        r = run_package(pdf, offset, pages, out, extra)
        lines = [l for l in (r.stdout + r.stderr).splitlines() if l.startswith(SUMMARY)]
        print("\n".join("      " + l for l in lines) or "      (sem saída)")
        if r.returncode != 0:
            print("      FALHOU:\n" + "\n".join("      " + l for l in r.stderr.splitlines()[-15:]))
    print(f"\nSaídas em: {out}")


if __name__ == "__main__":
    main()
