"""
Regressão rápida do pós-processamento do converter_v2.py (segundos; não usa
Docling nem Ollama).

Roda `converter_v2.py --so-pos` sobre os Markdowns de referência em
testes/referencia/ (saídas da conversão ORIGINAL, antes de qualquer correção
manual) e compara as contagens do relatório com as esperadas. Também grava os
relatórios em testes/saida/ para comparação detalhada (diff) com rodadas
anteriores.

Uso (na raiz do projeto):
    .\\venv\\Scripts\\python.exe testes\\regressao.py

Se uma mudança no script for intencional e alterar as contagens, confira o
diff dos relatórios e atualize ESPERADO abaixo (e a tabela em CONVERTER_V2.md §6).
"""

import re
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
VAULT = Path(r"C:\Users\paulo\OneDrive\MyKB\Deadlands")
REF = RAIZ / "testes" / "referencia"
SAIDA = RAIZ / "testes" / "saida"
PYTHON = RAIZ / "venv" / "Scripts" / "python.exe"

# (markdown de referência, PDF no vault, offset) -> (alterações, [REVISAR]) esperados
CASOS = [
    ("Savage Worlds - Edição Aventura.original.md",
     "Savage Worlds - Edição Aventura (Revisada) (v3_26.06.16).pdf", 2),
    ("Deadlands - Livro de Regras.original.md", "Deadlands - Livro de Regras (SWADE) (+).pdf", 2),
    ("Deadlands - Compêndio.original.md", "Deadlands - Compêndio (SWADE) (+).pdf", 2),
    ("Deadlands - Hell on the High Plains.original.md", "Deadlands - Hell on the High Plains.pdf", 2),
]
ESPERADO = {
    "Savage Worlds - Edição Aventura.original.md": (964, 85),
    "Deadlands - Livro de Regras.original.md": (586, 70),
    "Deadlands - Compêndio.original.md": (267, 18),
    "Deadlands - Hell on the High Plains.original.md": (552, 54),
}


def main():
    SAIDA.mkdir(parents=True, exist_ok=True)
    falhas = 0
    for nome_md, nome_pdf, offset in CASOS:
        entrada = SAIDA / nome_md
        shutil.copyfile(REF / nome_md, entrada)
        pdf = VAULT / nome_pdf
        if not pdf.is_file():
            print(f"PULADO  {nome_md}: PDF não encontrado em {pdf}")
            continue
        r = subprocess.run([str(PYTHON), str(RAIZ / "converter_v2.py"), "--so-pos",
                            str(entrada), str(pdf), str(offset)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        m = re.search(r"\((\d+) alterações, (\d+) para revisar\)", r.stdout)
        if not m:
            print(f"ERRO    {nome_md}\n{r.stdout[-800:]}\n{r.stderr[-1500:]}")
            falhas += 1
            continue
        obtido = (int(m.group(1)), int(m.group(2)))
        esperado = ESPERADO.get(nome_md)
        ok = obtido == esperado
        falhas += not ok
        print(f"{'OK     ' if ok else 'MUDOU  '} {nome_md}: {obtido[0]} alterações, {obtido[1]} [REVISAR]"
              + ("" if ok else f"  (esperado {esperado[0]} / {esperado[1]})"))
    shutil.rmtree(RAIZ / "__pycache__", ignore_errors=True)
    print("\nRelatórios em:", SAIDA)
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
