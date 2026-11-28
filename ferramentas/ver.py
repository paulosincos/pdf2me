"""Mostra a nota e a seção do livro lado a lado: python ver.py "Vantagens/Soldado.md" [linhas_extra]"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
VAULT = Path(r"C:\Users\paulo\OneDrive\MyKB\Deadlands")
LIVROS = {"Savage Worlds - Edição Aventura": "Savage Worlds - Edição Aventura.md",
          "Deadlands - Livro de Regras": "Deadlands - Livro de Regras.md",
          "Deadlands - Compêndio": "Deadlands - Compêndio.md"}
nota = (VAULT / "Regras" / sys.argv[1]).read_text(encoding="utf-8")
extra = int(sys.argv[2]) if len(sys.argv) > 2 else 0
linha = int(sys.argv[3]) if len(sys.argv) > 3 else None
livro = re.search(r'Livro:\s*\n\s*- "([^"]+)"', nota).group(1)
print("=" * 30, "NOTA")
print(nota)
linhas = (VAULT / "Livros" / LIVROS[livro]).read_text(encoding="utf-8").split("\n")
if linha is None:
    import json
    # gerado antes por: python conferir_notas.py saida_livros/conferencia
    dados = json.loads((Path(__file__).parent.parent / "saida_livros" / "conferencia" / "conferencia.json")
                       .read_text(encoding="utf-8"))
    r = next(d for d in dados if d["nota"] == sys.argv[1])
    linha = r["linha"]
    fim = linha + len(r["secao"].split("\n")) + extra
else:
    fim = linha + 40 + extra
print("=" * 30, f"LIVRO {livro} linha {linha}")
for k in range(linha - 1, min(len(linhas), fim)):
    if linhas[k].strip():
        print(f"{k + 1}: {linhas[k]}")
