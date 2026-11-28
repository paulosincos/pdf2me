"""
Confere as notas de Regras/ (Complicações, Vantagens, Poderes) contra os livros
convertidos: para cada nota, acha a seção no livro, alinha palavra a palavra e
lista o que SOBRA na nota (não está no livro) e o que FALTA (está na seção do
livro e não na nota). Também confere página e campos (Requisitos, Estágio,
Pontos de Poder, Alcance/Distância, Duração).

Uso:
    python conferir_notas.py PASTA_DOS_LIVROS_MD [saida.txt]

PASTA_DOS_LIVROS_MD deve ter os .md com os nomes dos PDFs
("Deadlands - Compêndio (SWADE) (+).md" etc.) ou os nomes do vault
("Deadlands - Compêndio.md"). Só lê; não altera nada.
"""

import difflib
import json
import re
import sys
import unicodedata
from pathlib import Path

VAULT = Path(r"C:\Users\paulo\OneDrive\MyKB\Deadlands")
PASTAS = ["Complicações", "Vantagens", "Poderes"]
NOMES = {  # Livro (YAML da nota) -> prefixo do .md convertido
    "Savage Worlds - Edição Aventura": "Savage Worlds - Edição Aventura",
    "Deadlands - Livro de Regras": "Deadlands - Livro de Regras",
    "Deadlands - Compêndio": "Deadlands - Compêndio",
}
RE_PAG = re.compile(r"^`?📄\s*`?Pág\.\s*(\d+)`?\s*$")
RE_TIT = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")


def norm(t):
    t = unicodedata.normalize("NFKC", t).lower()
    t = t.replace("–", "-").replace("—", "-").replace("’", "'").replace("“", '"').replace("”", '"')
    return t


def palavras(t):
    t = norm(t)
    t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
    t = re.sub(r"\s*\(consulte tamb[ée]m (?:\[[^\]]*\]\([^)]*\)(?:,\s*|\s+e\s+)?)+\)", "", t)  # links do vault
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"\[!\w+\][-+]?", " ", t)
    t = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", t)
    return re.findall(r"[\wà-ÿ]+(?:[.,/][\d]+)?|[+\-−]?\d+", t)


def chave_titulo(t):
    t = norm(re.sub(r"[*_`]", "", t))
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def ler_nota(caminho):
    txt = caminho.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", txt, re.S)
    yaml, corpo = (m.group(1), m.group(2)) if m else ("", txt)
    campos, atual = {}, None
    for l in yaml.split("\n"):
        mm = re.match(r"^([\wÀ-ÿ ]+):\s*(.*)$", l)
        if mm:
            atual = mm.group(1).strip()
            v = mm.group(2).strip().strip('"')
            campos[atual] = v if v else []
        elif l.strip().startswith("- ") and atual:
            if not isinstance(campos[atual], list):
                campos[atual] = [campos[atual]]
            campos[atual].append(l.strip()[2:].strip().strip('"'))
    h1 = re.search(r"^# (.+)$", corpo, re.M)
    pag = re.search(r"📄 `Pág\. ([^`]+)`", corpo)
    linhas = corpo.split("\n")
    i = next((k for k, l in enumerate(linhas) if "📕" in l), -1)
    descricao = "\n".join(linhas[i + 1:]).strip() if i >= 0 else corpo
    return {"campos": campos, "h1": h1.group(1).strip() if h1 else "", "pagina": pag.group(1) if pag else "",
            "descricao": descricao, "texto": txt}


def carregar_livro(caminho):
    linhas = caminho.read_text(encoding="utf-8").split("\n")
    pagina, paginas = None, []
    for l in linhas:
        m = RE_PAG.match(l.strip())
        if m:
            pagina = int(m.group(1))
        paginas.append(pagina)
    return linhas, paginas


def candidatos(linhas, nomes):
    chaves = {chave_titulo(n) for n in nomes if n}
    # também sem sufixo "(menor)/(maior)" e só o nome antes de "/"
    for n in list(chaves):
        chaves.add(re.sub(r"\s*(menor|maior|menor ou maior|menor maior)$", "", n).strip())
    achados = []
    for k, l in enumerate(linhas):
        s = l.strip()
        m = RE_TIT.match(s)
        t = m.group(2) if m else re.sub(r"^\*\*(.*)\*\*:?$", r"\1", s)
        if len(t) > 80:
            continue
        c = chave_titulo(t)
        c2 = re.sub(r"\s*(menor|maior|menor ou maior|menor maior)$", "", c).strip()
        if c in chaves or c2 in chaves:
            achados.append(k)
    return achados


def fim_da_secao(linhas, ini):
    m = RE_TIT.match(linhas[ini].strip())
    nivel = len(m.group(1)) if m else 7
    for k in range(ini + 1, min(len(linhas), ini + 600)):
        mm = RE_TIT.match(linhas[k].strip())
        if mm and len(mm.group(1)) <= nivel:
            return k
    return min(len(linhas), ini + 600)


def runs(opcodes, lado, ws, minimo=1):
    saida = []
    for tag, i1, i2, j1, j2 in opcodes:
        if tag in ("replace", "delete") and lado == "nota" and i2 - i1 >= minimo:
            saida.append(" ".join(ws[i1:i2]))
        if tag in ("replace", "insert") and lado == "livro" and j2 - j1 >= minimo:
            saida.append(" ".join(ws[j1:j2]))
    return saida


CAMPOS = ("Requisitos", "Estágio", "Pontos de Poder", "Alcance", "Distância", "Duração", "Manifestações",
          "Antecedentes Arcanos")
RE_CAMPO = re.compile(r"^\**(" + "|".join(CAMPOS) + r")\**\s*:\**\s*(.*)$", re.I)


def tirar_campos(bloco):
    """Tira as linhas de campo do começo da seção (comparadas à parte com o YAML),
    inclusive a continuação quebrada ("Manifestações: Lampejo," + "areia nos olhos")."""
    saida, inicio, em_campo = [], True, False
    for l in bloco:
        s = l.strip().lstrip("- ").strip()
        if inicio and not s:
            continue
        if inicio and RE_CAMPO.match(s):
            em_campo = True
            continue
        if inicio and em_campo and re.match(r"^[a-zà-ÿ]", s) and not s.endswith(":"):
            continue   # continuação do campo anterior
        inicio = False
        saida.append(l)
    return saida


def campos_do_livro(linhas, ini):
    achados, ultimo = {}, None
    for l in linhas[ini + 1:ini + 30]:
        s = l.strip().lstrip("- ").strip()
        if RE_PAG.match(s) or not s:
            continue
        m = RE_CAMPO.match(s)
        if m:
            ultimo = m.group(1).capitalize() if m.group(1).lower() != "pontos de poder" else "Pontos de Poder"
            achados[ultimo] = m.group(2).strip()
            continue
        if ultimo and re.match(r"^[a-zà-ÿ]", s):
            achados[ultimo] += " " + s
            continue
        break
    return achados


SINONIMOS = {"Alcance": "Distância", "Distância": "Distância"}


def comparar_campos(nota, livro):
    """Diferenças entre campos do YAML e do livro (palavras normalizadas)."""
    dif = []
    for k, v in livro.items():
        chave = SINONIMOS.get(k, k)
        if chave == "Antecedentes arcanos":
            continue
        yaml = nota["campos"].get(chave if chave != "Requisitos" else "Requisitos")
        if chave == "Estágio":
            yaml = nota["campos"].get("Estágio")
        if isinstance(yaml, list):
            yaml = ", ".join(yaml)
        if yaml is None:
            dif.append(f"{chave}: ausente na nota; livro '{v}'")
        elif palavras(yaml) != palavras(v):
            dif.append(f"{chave}: nota '{yaml}' x livro '{v}'")
    return dif


def conferir(nota, livro_linhas, livro_paginas):
    nomes = [nota["h1"], nota["campos"].get("Nome", "")]
    al = nota["campos"].get("aliases", [])
    nomes += al if isinstance(al, list) else [al]
    nw = palavras(nota["descricao"])
    melhor = None
    for ini in candidatos(livro_linhas, nomes):
        fim = fim_da_secao(livro_linhas, ini)
        # janela: seção pelo título + folga (continuações em títulos irmãos ou sem '#')
        janela_fim = min(len(livro_linhas), max(fim, ini + 1) + 60)
        bloco = [l for l in livro_linhas[ini + 1:janela_fim] if not RE_PAG.match(l.strip())]
        bloco = tirar_campos(bloco)
        sw = palavras("\n".join(bloco))
        sm = difflib.SequenceMatcher(None, nw, sw, autojunk=False)
        casadas = sum(b.size for b in sm.get_matching_blocks())
        if melhor is None or casadas > melhor[0]:
            melhor = (casadas, ini, fim, sw, sm)
    if melhor is None:
        return {"status": "NÃO ACHADO"}
    casadas, ini, fim, sw, sm = melhor
    blocos = [b for b in sm.get_matching_blocks() if b.size]
    # extensão no livro: do início da seção até o último trecho casado ou o fim da seção
    secao_ws = palavras("\n".join(tirar_campos([l for l in livro_linhas[ini + 1:fim]
                                                if not RE_PAG.match(l.strip())])))
    ultimo = max((b.b + b.size for b in blocos), default=0)
    limite = max(ultimo, len(secao_ws))
    sm2 = difflib.SequenceMatcher(None, nw, sw[:limite], autojunk=False)
    ops = sm2.get_opcodes()
    sobra = runs(ops, "nota", nw)
    falta = runs(ops, "livro", sw[:limite])
    # página: marcador em vigor no título; se o título é a 1ª coisa da página, o marcador vem antes
    pagina = livro_paginas[ini]
    # falta no fim da seção (depois do último trecho casado de 3+ palavras): menos confiável
    grandes = [bb for bb in sm2.get_matching_blocks() if bb.size >= 3]
    fim_casado = max((bb.b + bb.size for bb in grandes), default=0)
    falta, falta_fim = [], []
    for tag, i1, i2, j1, j2 in ops:
        if tag in ("replace", "insert") and j2 > j1:
            (falta_fim if j1 >= fim_casado else falta).append(" ".join(sw[j1:j2]))
    return {"status": "ok", "linha": ini + 1, "titulo_livro": livro_linhas[ini].strip(),
            "cobertura": casadas / max(1, len(nw)), "sobra": sobra, "falta": falta,
            "pagina_livro": pagina, "falta_fim": falta_fim, "campos_livro": campos_do_livro(livro_linhas, ini), "secao": "\n".join(livro_linhas[ini:max(fim, ini + 1)])}


def main():
    pasta = Path(sys.argv[1])
    saida = Path(sys.argv[2]) if len(sys.argv) > 2 else pasta / "conferencia.txt"
    livros = {}
    for nome, prefixo in NOMES.items():
        arq = sorted(p for p in pasta.glob(prefixo + "*.md") if not p.name.endswith((".pos.md",)))
        if arq:
            livros[nome] = carregar_livro(arq[0])
    resultado, linhas_rel = [], []
    for sub in PASTAS:
        for arq in sorted((VAULT / "Regras" / sub).glob("*.md")):
            nota = ler_nota(arq)
            lv = nota["campos"].get("Livro", [])
            lv = lv[0] if isinstance(lv, list) and lv else lv
            if lv not in livros:
                resultado.append({"nota": f"{sub}/{arq.name}", "status": f"livro ausente: {lv}"})
                continue
            r = conferir(nota, *livros[lv])
            if r.get("status") == "ok":
                r["campos_dif"] = comparar_campos(nota, r["campos_livro"])
            r["nota"] = f"{sub}/{arq.name}"
            r["pagina_nota"] = nota["pagina"]
            resultado.append(r)
    for r in resultado:
        if r.get("status") != "ok":
            linhas_rel.append(f"!! {r['nota']}: {r['status']}")
            continue
        pag_ok = str(r["pagina_livro"]) == r["pagina_nota"]
        n_sobra = sum(len(s.split()) for s in r["sobra"])
        n_falta = sum(len(s.split()) for s in r["falta"])
        marca = "OK" if not (n_sobra or n_falta or r["falta_fim"] or r["campos_dif"]) and pag_ok else "**"
        linhas_rel.append(f"{marca} {r['nota']}  linha {r['linha']}  cobertura {r['cobertura']:.0%}  "
                          f"sobra {n_sobra}  falta {n_falta}  pág nota {r['pagina_nota']} livro {r['pagina_livro']}")
        for s in r["sobra"]:
            linhas_rel.append(f"     + {s[:300]}")
        for s in r["falta"]:
            linhas_rel.append(f"     - {s[:300]}")
        for s in r["falta_fim"]:
            linhas_rel.append(f"     -fim {s[:200]}")
        for d in r.get("campos_dif", []):
            linhas_rel.append(f"     CAMPO {d[:300]}")
    saida.write_text("\n".join(linhas_rel) + "\n", encoding="utf-8")
    (saida.with_suffix(".json")).write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
    ok = sum(1 for l in linhas_rel if l.startswith("OK"))
    print(f"{ok} notas sem diferença; {sum(1 for l in linhas_rel if l.startswith(('**', '!!')))} com diferença. -> {saida}")


if __name__ == "__main__":
    main()
