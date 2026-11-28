"""
Conversão REAL (Docling + Ollama) dos trechos de teste do converter_v2.py.
Demora: de 1 a 5 minutos por trecho. Roda um trecho de cada vez (o Ollama
local tem paralelismo 1).

Uso (na raiz do projeto):
    .\\venv\\Scripts\\python.exe testes\\trechos.py              # todos os trechos
    .\\venv\\Scripts\\python.exe testes\\trechos.py numenera     # só os que contêm o texto

Cada rodada grava numa pasta nova testes/trechos_AAAAMMDD-HHMMSS/ (Markdown,
relatório e imagens por trecho) e imprime o resumo do console de cada um.
O que esperar de cada trecho está em CONVERTER_V2.md §5 e §6.
"""

import subprocess
import sys
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
VAULT = Path(r"C:\Users\paulo\OneDrive\MyKB\Deadlands")
PYTHON = RAIZ / "venv" / "Scripts" / "python.exe"

TRECHOS = [  # (PDF no vault, offset, páginas do PDF, o que observar)
    ("Savage Worlds - Edição Aventura (Revisada) (v3_26.06.16).pdf", 2, "21-24",
     "tabelas de habilidades raciais: Construto = 8, Volumoso = -2"),
    ("Savage Worlds - Edição Aventura (Revisada) (v3_26.06.16).pdf", 2, "36-41",
     "3 quadros (Mudanças de Perícias, Modificadores Abrangentes, Reações); nenhuma sombra recuperada"),
    ("Deadlands - Livro de Regras (SWADE) (+).pdf", 2, "9-16",
     "4 quadros; recuperadas: casa assombrada (pág. 12) e ilustrações reais, sem couro/moldura"),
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

RESUMO = ("Ilustrações:", "Imagens não detectadas", "Quadros flutuantes", "Relatório:", "Aviso",
          "Erro", "Traceback", "Error")


def main():
    filtro = " ".join(sys.argv[1:]).lower()
    saida = RAIZ / "testes" / time.strftime("trechos_%Y%m%d-%H%M%S")
    saida.mkdir(parents=True)
    for pdf, offset, paginas, esperar in TRECHOS:
        if filtro and filtro not in pdf.lower():
            continue
        print(f"===== {pdf}  PDF {paginas}\n      esperado: {esperar}", flush=True)
        r = subprocess.run([str(PYTHON), str(RAIZ / "converter_v2.py"), str(VAULT / pdf), str(saida),
                            str(offset), f"--paginas={paginas}"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        linhas = [l for l in (r.stdout + r.stderr).splitlines() if l.startswith(RESUMO) or "Traceback" in l]
        print("\n".join("      " + l for l in linhas) or "      (sem saída - ver abaixo)")
        if r.returncode != 0:
            print((r.stdout + r.stderr)[-2000:])
    print("\nResultados em:", saida)


if __name__ == "__main__":
    main()
