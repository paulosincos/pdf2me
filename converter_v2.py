"""
converter_v2.py - Converte livros em PDF para Markdown (Obsidian) com Docling
e corrige, num pós-processamento, os problemas típicos da conversão.

>>> Guia de manutenção completo (regras, limites, testes): CONVERTER_V2.md
>>> Pendências e ideias: PENDENCIAS.md

  1. Hierarquia de títulos pelos MARCADORES (bookmarks) do PDF; sem marcador,
     pelo tamanho da fonte; aberturas de capítulo ("CAPÍTULO 1") viram "#".
     Falsos títulos (cabeçalhos de tabela, preços, perfis) viram texto;
     rótulos ("Habilidades Especiais:") viram negrito.
  2. Títulos dos marcadores que o Docling não detectou são inseridos.
  3. Exporta o documento inteiro de uma vez (não quebra tabelas/parágrafos);
     marcadores `📄 Pág. X` nas quebras de página, fora das tabelas.
  4. Tabelas de rolagem que viraram listas são reconstruídas; linhas de seção
     mescladas viram negrito; tabelas desalinhadas são só avisadas.
  5. Imagens: na dúvida, mantém; triagem DESENHO x texto pelo Ollama;
     troca recortes pela imagem original do PDF; recupera ilustrações que o
     Docling não detectou; ignora fundos, sombras, fitas e molduras.
  6. Quadros flutuantes viram callouts "> [!note]"; só são movidos quando
     partem uma frase e o modelo confirma que o texto continua.
  7. Junta palavras hifenizadas.
  8. Remove marcas d'água e cabeçalhos corridos (texto repetido no PDF).
  9. Offset automático (auto) e modo perfil (--perfil).

Uso:
  python converter_v2.py "livro.pdf" [pasta_saida] [offset_paginas|auto] [--paginas=30-45]
  python converter_v2.py --so-pos "livro.md" "livro.pdf" [offset_paginas|auto]
  python converter_v2.py --perfil "livro.pdf" [--salvar [pasta]]

  --manter-repetidos  não remove marcas d'água/cabeçalhos corridos.
  --sem-mover-quadros não consulta o modelo para mover quadros.
  --imagens=auto|ocr|modelo  como ler as figuras (padrão auto): auto = OCR faz a
                 triagem e o modelo só transcreve imagens com texto; ocr = nunca
                 usa o modelo; modelo = o modelo analisa todas (mais lento).
  --config=arq.json   substitui limites numéricos (ex. {"MIN_CARACTERES_QUADRO": 200}).

  --paginas=A-B  converte só as páginas A a B do PDF (para testes rápidos).
  --modelo=NOME  modelo de visão do Ollama (padrão: gemma:gen).
  --sem-marcadores  ignora os marcadores do PDF e usa só o tamanho da fonte
                 (é o que acontece automaticamente com PDFs sem marcadores).
  --limiar-fonte=3.5%  fração mínima de títulos para um tamanho de fonte
                 ganhar nível próprio. Suba se títulos decorativos estiverem
                 empurrando os níveis para baixo; desça se um nível real sumir.
  --so-pos       aplica só o pós-processamento a um Markdown já convertido
                 (grava "<nome>.pos.md", sem alterar o original).

  offset_paginas = (página do PDF) - (página impressa do livro).
  Ex.: se a pág. 1 do livro é a pág. 3 do PDF, o offset é 2.

Além do .md, grava "<nome>.relatorio.txt" listando tudo o que foi alterado
no pós-processamento, para revisão.

Dependências: docling (só para a conversão), pypdf (pip install pypdf) e
Ollama local com um modelo de visão (padrão gemma:gen).
"""

import base64
import difflib
import io
import json
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path

from pypdf import PdfReader

MARCADOR_PAGINA = "`📄 Pág. {}`"
RE_MARCADOR = re.compile(r"^`?📄\s*`?Pág\.\s*(\d+)`?\s*$")
QUEBRA_PAGINA = "<!-- quebra-de-pagina -->"
RE_TITULO = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
MODELO = "gemma:gen"   # modelo de visão no Ollama (--modelo=)
OLLAMA = "http://localhost:11434"
LIMIAR_FONTE = 0.035   # fração mínima de títulos para um tamanho de fonte virar nível (--limiar-fonte=)


# ---------------------------------------------------------------------------
# Utilidades de texto
# ---------------------------------------------------------------------------

def normalizar(texto):
    """Minúsculas, sem acentos, só letras/números separados por espaço."""
    texto = RE_MARCA_QUADRO.sub("", texto)
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", texto).strip()


def compacto(texto):
    """Normaliza e remove todos os espaços (tolera hifenização e quebras)."""
    return normalizar(texto).replace(" ", "")


def parecido(a, b):
    # "ABYKOS 4 (12)" (título com nível/valores) x "Abykos" (marcador)
    a = re.sub(r"(\s+[\d/]+(\s*\(\d+\))?)+\s*$", "", RE_MARCA_QUADRO.sub("", a))
    b = re.sub(r"(\s+[\d/]+(\s*\(\d+\))?)+\s*$", "", RE_MARCA_QUADRO.sub("", b))
    na, nb = normalizar(a), normalizar(b)
    if not na or not nb:
        return False
    if na == nb:
        return True
    curto, longo = sorted((na, nb), key=len)
    # "Androide" x "Androides" sim; "Golden" x "Golden City Brewery" não
    if len(curto) >= 6 and longo.startswith(curto) and len(curto) >= 0.6 * len(longo):
        return True
    # "de Liderança" (marcador) x "Vantagens De Liderança" (título impresso)
    curto, longo = sorted((na, nb), key=len)
    if len(curto) >= 5 and longo.endswith(" " + curto):
        return True
    return difflib.SequenceMatcher(None, na, nb).ratio() >= 0.88


# ---------------------------------------------------------------------------
# Marcadores (bookmarks) do PDF
# ---------------------------------------------------------------------------

def ler_marcadores(reader):
    """Retorna lista de dicts {titulo, nivel, pagina_pdf, lateral} na ordem do PDF."""
    brutos = []

    def percorrer(itens, profundidade):
        for item in itens:
            if isinstance(item, list):
                percorrer(item, profundidade + 1)
                continue
            try:
                pagina = reader.get_destination_page_number(item) + 1
            except Exception:
                continue
            titulo = (item.title or "").strip()
            if titulo:
                brutos.append((profundidade, titulo, pagina))

    percorrer(reader.outline, 0)
    if not brutos:
        return []

    # Nível base: a profundidade mais rasa com pelo menos 3 marcadores
    # (ignora nós como "Capa" ou o nome do arquivo no topo da árvore).
    contagem = {}
    for p, _, _ in brutos:
        contagem[p] = contagem.get(p, 0) + 1
    base = min((p for p, n in contagem.items() if n >= 3), default=0)

    marcadores = []
    for profundidade, titulo, pagina in brutos:
        if profundidade < base:
            continue
        lateral = titulo.startswith("[") and titulo.rstrip().endswith("]")
        titulo_limpo = titulo.strip().strip("[]").strip()
        marcadores.append({
            "titulo": titulo_limpo,
            "nivel": min(6, profundidade - base + 1),
            "pagina_pdf": pagina,
            "lateral": lateral,
            "usado": False,
        })
    return marcadores


# ---------------------------------------------------------------------------
# Tamanho de fonte (alternativa quando não há marcadores)
# ---------------------------------------------------------------------------

class Fontes:
    """Lê, sob demanda, os trechos de texto de cada página com o tamanho de fonte
    efetivo e infere o nível de um título pelo tamanho."""

    def __init__(self, reader):
        self.reader = reader
        self.cache = {}
        self.chars_por_tamanho = {}
        self.niveis_por_rank = None   # tamanho -> nível (pelo ranking de tamanhos)
        self.calibracao = {}          # tamanho -> {nível: votos} (pelos marcadores)

    def trechos(self, pagina):
        if pagina in self.cache:
            return self.cache[pagina]
        brutos = []

        def visitor(texto, cm, tm, font_dict, font_size):
            t = (texto or "").strip()
            if not t or not font_size:
                return
            escala = (tm[2] ** 2 + tm[3] ** 2) ** 0.5 * ((cm[2] ** 2 + cm[3] ** 2) ** 0.5 or 1)
            brutos.append((t, round(font_size * (escala or 1), 1)))

        try:
            self.reader.pages[pagina - 1].extract_text(visitor_text=visitor)
        except Exception:
            pass
        # junta trechos consecutivos do mesmo tamanho ("REGRAS" + "SITUACIONAIS")
        trechos = []
        for t, tam in brutos:
            if trechos and trechos[-1][1] == tam:
                trechos[-1][0] += " " + t
            else:
                trechos.append([t, tam])
        self.cache[pagina] = [(compacto(t), tam) for t, tam in trechos]
        return self.cache[pagina]

    def preparar_ranking(self, paginas):
        """Ranking só com os tamanhos dos títulos que o Docling detectou.
        Títulos '#' (capítulos) ficam fora; os demais tamanhos viram níveis 2, 3, 4..."""
        contagem = {}
        for pagina_pdf, linhas in paginas:
            if pagina_pdf is None:
                continue
            for linha in linhas:
                m = RE_TITULO.match(linha)
                if not m or len(m.group(1)) == 1 or eh_falso_titulo(m.group(2)) or eh_rotulo(m.group(2)):
                    continue
                tam = self.tamanho(pagina_pdf, m.group(2))
                if tam:
                    contagem[tam] = contagem.get(tam, 0) + 1
        # agrupa tamanhos próximos (diferença < 4%) e descarta os raros
        grupos = []
        for tam in sorted(contagem, reverse=True):
            if grupos and grupos[-1][0] - tam < grupos[-1][0] * 0.04:
                grupos[-1][1].append(tam)
            else:
                grupos.append([tam, [tam]])
        total = sum(contagem.values()) or 1
        # só tamanhos frequentes (>= LIMIAR_FONTE dos títulos) ganham nível próprio;
        # títulos decorativos/raros herdam o nível do tamanho frequente mais próximo
        validos = [g for g in grupos if sum(contagem[t] for t in g[1]) >= max(3, total * LIMIAR_FONTE)]
        self.niveis_por_rank = {}
        for n, (_, membros) in enumerate(validos):
            for t in membros:
                self.niveis_por_rank[t] = min(6, n + 2)
        for g in grupos:                         # raros: nível do grupo válido mais próximo
            for t in g[1]:
                if t not in self.niveis_por_rank and validos:
                    viz = min(validos, key=lambda v: abs(v[0] - t))
                    self.niveis_por_rank[t] = self.niveis_por_rank[viz[1][0]]

    def tamanho(self, pagina, texto):
        alvo = compacto(texto)
        if len(alvo) < 3:
            return None
        for p in (pagina, pagina - 1, pagina + 1):
            for c, tam in self.trechos(p):
                if c == alvo or (len(alvo) >= 6 and alvo in c and len(c) <= len(alvo) * 1.6):
                    return tam
        return None

    def votar(self, tamanho, nivel):
        if tamanho is not None:
            v = self.calibracao.setdefault(tamanho, {})
            v[nivel] = v.get(nivel, 0) + 1

    def nivel(self, tamanho):
        if tamanho is None:
            return None
        if tamanho in self.calibracao:                      # calibrado pelos marcadores
            v = self.calibracao[tamanho]
            return max(v, key=v.get)
        return (self.niveis_por_rank or {}).get(tamanho)   # ranking de tamanhos


# ---------------------------------------------------------------------------
# Estrutura de páginas
# ---------------------------------------------------------------------------

def dividir_em_paginas(md, offset):
    """Divide o Markdown pelos marcadores de página.
    Retorna lista de [pagina_pdf_ou_None, linhas]."""
    paginas = [[None, []]]
    for linha in md.split("\n"):
        m = RE_MARCADOR.match(linha.strip())
        if m:
            paginas.append([int(m.group(1)) + offset, []])
        else:
            paginas[-1][1].append(linha)
    # Conteúdo antes do 1º marcador: atribui às páginas iniciais do PDF
    if paginas[0][1] and paginas[0][0] is None:
        paginas[0][0] = 1
    return paginas


def juntar_paginas(paginas, offset):
    partes = []
    for pagina_pdf, linhas in paginas:
        texto = "\n".join(linhas).strip("\n")
        if pagina_pdf is not None and pagina_pdf - offset > 0 and partes:
            partes.append(MARCADOR_PAGINA.format(pagina_pdf - offset))
        elif pagina_pdf is not None and pagina_pdf - offset > 0 and not partes:
            partes.append(MARCADOR_PAGINA.format(pagina_pdf - offset))
        if texto:
            partes.append(texto)
    return "\n\n".join(partes) + "\n"


# ---------------------------------------------------------------------------
# 1. Títulos pelos marcadores
# ---------------------------------------------------------------------------

def eh_rotulo(texto):
    """Rótulos de bloco: 'Habilidades Especiais:', 'Perícias:', 'Nível de Medo: 4', 'FEAR LEVEL: 2'."""
    texto = RE_MARCA_QUADRO.sub("", texto).strip()
    if texto.endswith(":") and len(texto.split()) <= 4:
        return True
    # "Nível de Medo: 4", "FEAR LEVEL: 2" sim; "Tabela 1-2: Raças" não (valor é nome, não número/código)
    m = re.match(r"^([^:]{2,30}):\s*([\w+\-–/]{1,6})$", texto)
    if not m or len(texto.split()) > 5 or re.match(r"(?i)(tabela|table|quadro)\b", m.group(1)):
        return False
    return bool(re.search(r"\d", m.group(2))) or len(m.group(2)) <= 3


def eh_falso_titulo(texto):
    """Cabeçalhos de tabela, preços e linhas de perfil que viraram título."""
    texto = RE_MARCA_QUADRO.sub("", texto).strip()
    m = RE_CABECALHO.match(texto)
    if m and not re.match(r"(?i)d[aeo]s?\b", m.group(2)):   # "Bônus De Cobertura" é título real
        return True
    if RE_CABECALHO_SO.match(texto):
        return True
    if re.search(r"\$\s?[\d.,]+", texto):                 # preço
        return True
    if re.match(r"^[\d\s.,/+\-–()]+$", texto):             # só números
        return True
    if re.match(r"^(Movimentação|Resistência|Aparar|Atributos|Perícias)\s*:", texto):
        return True
    # linha de atributos de perfil: "For 5, Des 4, Con 1, Int -5, Sab 0, Car -4"
    if len(re.findall(r"\b[A-ZÀ-Ú][a-zà-ú]{1,3}\.?\s*[+\-–]?\d+", texto)) >= 3:
        return True
    if re.match(r"^[A-Z]{1,4}\s*[\d/]+$", texto):          # código + número: "ND 1/4", "CR 3"
        return True
    if texto.lower() in {"item", "custo peso", "item custo peso", "resultado", "efeito",
                         "lesão", "habilidade", "obstáculo", "cobertura", "veículo", "pen."}:
        return True
    return False


def corrigir_titulos(paginas, marcadores, fontes, rel):
    por_pagina = {}
    for mk in marcadores:
        por_pagina.setdefault(mk["pagina_pdf"], []).append(mk)

    # 1ª passada: calibra tamanho de fonte -> nível com os títulos que estão nos marcadores
    if marcadores:
        for pagina_pdf, linhas in paginas:
            if pagina_pdf is None:
                continue
            cand = [mk for p in (pagina_pdf - 1, pagina_pdf, pagina_pdf + 1) for mk in por_pagina.get(p, [])]
            for linha in linhas:
                m = RE_TITULO.match(linha)
                if m:
                    alvo = next((mk for mk in cand if parecido(m.group(2), mk["titulo"])), None)
                    if alvo:
                        fontes.votar(fontes.tamanho(pagina_pdf, m.group(2)), alvo["nivel"])

    ultimo_nivel = 1
    ultimo_marcador = 0
    for pagina_pdf, linhas in paginas:
        if pagina_pdf is None:
            continue
        candidatos = [mk for p in (pagina_pdf - 1, pagina_pdf, pagina_pdf + 1)
                      for mk in por_pagina.get(p, [])]
        for i, linha in enumerate(linhas):
            m = RE_TITULO.match(linha)
            if not m:
                continue
            texto = m.group(2).strip()
            alvo = next((mk for mk in candidatos
                         if not mk["usado"] and parecido(texto, mk["titulo"])), None)
            if alvo:
                alvo["usado"] = True
                ultimo_nivel = ultimo_marcador = alvo["nivel"]
                novo = "#" * alvo["nivel"] + " " + texto
                if novo != linha:
                    rel.append(f"Pág. PDF {pagina_pdf}: nível ajustado  '{linha}' -> '{novo}'")
                linhas[i] = novo
                continue
            # Título repetido em página seguinte (cabeçalho de continuação)
            repetido = next((mk for mk in candidatos
                             if mk["usado"] and normalizar(texto) == normalizar(mk["titulo"])
                             and mk["pagina_pdf"] < pagina_pdf), None)
            if repetido and i < 6:
                rel.append(f"Pág. PDF {pagina_pdf}: título de continuação removido  '{linha}'")
                linhas[i] = ""
                continue
            # abertura de capítulo sem marcador: "CAPÍTULO" e/ou um número sozinho logo antes,
            # no topo da página (ex.: Tormenta 20: "1" + "Construção de personagem")
            anteriores = [(k, l.strip()) for k, l in enumerate(linhas[:i]) if l.strip()]
            topo = all(re.fullmatch(r"(?i)(cap[ií]tulo|chapter)?\s*\d{0,2}|!\[.*|<!--.*", t)
                       for _, t in anteriores)
            if anteriores and topo and any(re.fullmatch(r"(?i)(cap[ií]tulo|chapter)\s*\d{0,2}|\d{1,2}", t)
                                           for _, t in anteriores[-3:]):
                for k, t in anteriores[-3:]:
                    if re.fullmatch(r"(?i)(cap[ií]tulo|chapter)\s*\d{0,2}|\d{1,2}", t):
                        linhas[k] = ""
                ultimo_nivel = 1
                novo = "# " + texto
                rel.append(f"[REVISAR] Pág. PDF {pagina_pdf}: abertura de capítulo  '{linha}' -> '{novo}'")
                linhas[i] = novo
                continue
            if eh_rotulo(texto):
                linhas[i] = f"**{texto}**"
                rel.append(f"Pág. PDF {pagina_pdf}: rótulo em negrito  '{linha}'")
            elif eh_falso_titulo(texto):
                linhas[i] = texto
                rel.append(f"Pág. PDF {pagina_pdf}: falso título (tabela/preço/perfil) virou texto  '{linha}'")
            elif (nivel_fonte := fontes.nivel(fontes.tamanho(pagina_pdf, texto))) is not None:
                # um título fora dos marcadores não pode ocupar um nível que os
                # marcadores cobrem: fica abaixo do último título dos marcadores
                if ultimo_marcador and nivel_fonte <= ultimo_marcador:
                    nivel_fonte = min(6, ultimo_marcador + 1)
                ultimo_nivel = nivel_fonte
                novo = "#" * nivel_fonte + " " + texto
                if novo != linha:
                    rel.append(f"Pág. PDF {pagina_pdf}: nível pelo tamanho da fonte  '{linha}' -> '{novo}'")
                linhas[i] = novo
            elif len(m.group(1)) == 1:
                ultimo_nivel = 1   # títulos "#" sem marcador (Créditos, Índice...) ficam como estão
            else:
                nivel = min(6, ultimo_nivel + 1)
                novo = "#" * nivel + " " + texto
                if novo != linha:
                    rel.append(f"[REVISAR] Pág. PDF {pagina_pdf}: título sem marcador, nível relativo  '{linha}' -> '{novo}'")
                linhas[i] = novo


# ---------------------------------------------------------------------------
# 2. Títulos ausentes
# ---------------------------------------------------------------------------

def inserir_titulos_ausentes(paginas, marcadores, reader, rel):
    indice = {p: linhas for p, linhas in paginas if p is not None}
    cache_texto = {}

    def texto_pdf(p):
        if p not in cache_texto:
            try:
                cache_texto[p] = (reader.pages[p - 1].extract_text() or "").split("\n")
            except Exception:
                cache_texto[p] = []
        return cache_texto[p]

    for mk in marcadores:
        if mk["usado"]:
            continue
        if len(compacto(mk["titulo"])) <= 2:
            continue      # entradas de índice/navegação ("1", "A") não são títulos do texto
        p = mk["pagina_pdf"]
        linhas = indice.get(p)
        if linhas is None and (p < min(indice) or p > max(indice)):
            continue   # fora das páginas convertidas (--paginas)
        if linhas is None:
            rel.append(f"[REVISAR] Título ausente sem página no Markdown: '{mk['titulo']}' (PDF {p})")
            continue
        alvo = compacto(mk["titulo"])

        # já é o título de um callout de quadro flutuante
        if any(l.startswith("> [!") and compacto(l.split("]", 1)[-1]) == alvo for l in linhas):
            mk["usado"] = True
            continue

        # (a) título presente como linha comum no Markdown
        pos = next((i for i, l in enumerate(linhas)
                    if l.strip() and compacto(l.strip().strip("*")) == alvo), None)

        # (b) localizar pelo texto do PDF: título (em 1 a 3 linhas) + início do parágrafo seguinte
        if pos is None:
            pdf = texto_pdf(p)
            for k in range(len(pdf)):
                for n in (1, 2, 3):
                    if compacto(" ".join(pdf[k:k + n])) == alvo:
                        seguinte = compacto(" ".join(pdf[k + n:k + n + 3]))[:25]
                        if len(seguinte) >= 12:
                            pos = next((i for i, l in enumerate(linhas)
                                        if compacto(l).startswith(seguinte)
                                        or compacto(re.sub(r"^[-*]\s+", "", l)).startswith(seguinte)), None)
                        break
                if pos is not None:
                    break
            if pos is not None and linhas[pos].startswith(">"):
                rel.append(f"[REVISAR] Título '{mk['titulo']}' (PDF {p}) fica dentro de um quadro; não inserido")
                mk["usado"] = True
                continue
            if pos is not None:
                linhas.insert(pos, "")
                linhas.insert(pos, "#" * mk["nivel"] + " " + mk["titulo"])
                mk["usado"] = True
                rel.append(f"Pág. PDF {p}: título inserido  '{'#' * mk['nivel']} {mk['titulo']}'")
                continue
        else:
            linhas[pos] = "#" * mk["nivel"] + " " + mk["titulo"]
            mk["usado"] = True
            rel.append(f"Pág. PDF {p}: linha comum promovida a título  '{'#' * mk['nivel']} {mk['titulo']}'")
            continue

        rel.append(f"[REVISAR] Título dos marcadores não localizado: '{mk['titulo']}' (PDF {p}, nível {mk['nivel']})")


# ---------------------------------------------------------------------------
# 3. Tabelas de rolagem que viraram listas
# ---------------------------------------------------------------------------

CHAVES_TABELA = r"(?:\d*d\d+|Carta|Valor|Pen\.|Bônus|Gravidade|Custo|Item)"
RE_CABECALHO = re.compile(rf"^(?:#+\s+)?({CHAVES_TABELA})\s+(\S.{{0,30}})$", re.I)
RE_CABECALHO_SO = re.compile(rf"^(?:#+\s+)?({CHAVES_TABELA})$", re.I)
CARTAS = ("Curinga Vermelho", "Curinga Preto", "Dois", "Três", "Quatro", "Cinco",
          "Seis", "Sete", "Oito", "Nove", "Dez", "Valete", "Dama", "Rei", "Ás")
RE_LINHA = re.compile(r"^(?:-\s+)?([-+]?\d+(?:\s*[-–/]\s*[-+]?\d+)*(?:\+X)?)\s+(\S.*)$")


def linha_de_tabela(linha):
    t = linha.strip()
    m = RE_LINHA.match(t)
    if m:
        return m.group(1).replace(" ", ""), m.group(2)
    t2 = t[2:] if t.startswith("- ") else t
    for carta in CARTAS:
        if t2 == carta or t2.startswith(carta + " "):
            return carta, t2[len(carta):].strip()
    return None


def reconstruir_tabelas(paginas, rel):
    for pagina_pdf, linhas in paginas:
        i = 0
        while i < len(linhas):
            t = linhas[i].strip()
            cab = None
            fim_cab = i
            titulos_preservados = []
            m = RE_CABECALHO.match(t)
            if t.startswith("#"):
                m = None
            if m and not linha_de_tabela(t):
                cab = (m.group(1), m.group(2))
            elif not t.startswith("#"):
                m1 = RE_CABECALHO_SO.match(t)
                if m1:
                    j = i + 1
                    while j < len(linhas):
                        s = linhas[j].strip()
                        if not s:
                            j += 1
                        elif s.startswith("#"):         # título real entre as duas metades
                            titulos_preservados.append(s)
                            j += 1
                        else:
                            break
                    if j < len(linhas):
                        seg = linhas[j].strip()
                        if 0 < len(seg.split()) <= 3 and not linha_de_tabela(seg):
                            cab = (m1.group(1), seg)
                            fim_cab = j
            if not cab:
                i += 1
                continue

            # Coleta as linhas da tabela
            j = fim_cab + 1
            linhas_tab, prefixo, vazios_seguidos = [], [], 0
            while j < len(linhas):
                s = linhas[j].strip()
                if not s:
                    vazios_seguidos += 1
                    j += 1
                    continue
                if s.startswith("#") or s.startswith("|") or s.startswith("!["):
                    break
                lt = linha_de_tabela(s)
                sub = (lt and linhas_tab and re.search(r"Role 1d6:", linhas_tab[-1][1])
                       and re.fullmatch(r"[1-6](?:-[1-6])?", lt[0]))
                if sub:
                    # sub-rolagem (1d6) dentro da linha anterior
                    linhas_tab[-1][1] += "<br>" + " ".join(prefixo + [lt[0] + " " + lt[1]]).strip()
                    prefixo = []
                    # se o texto da linha começa com outra sub-rolagem ("5-9 1-2 Rompido")
                elif lt and prefixo and re.search(r"Role 1d6:\s*$", prefixo[-1]) \
                        and re.fullmatch(r"[1-6](?:-[1-6])?", lt[0]):
                    # "Cabeça: ... Role 1d6:" + "1-3 Cicatriz": o valor da linha se perdeu
                    linhas_tab.append(["", " ".join(prefixo) + "<br>" + lt[0] + " " + lt[1]])
                    prefixo = []
                elif re.fullmatch(r"(?:-\s+)?\d+(?:-\d+)?", RE_MARCA_QUADRO.sub("", s).strip()) \
                        and not any(not v for v, _ in linhas_tab):
                    # "- 11" sozinho: o texto da linha vem no parágrafo seguinte
                    v = re.sub(r"^-\s+", "", RE_MARCA_QUADRO.sub("", s).strip())
                    linhas_tab.append([v, ""])
                elif not lt and linhas_tab and linhas_tab[-1][1] == "" and linhas_tab[-1][0]:
                    linhas_tab[-1][1] = s.lstrip("- ")
                elif re.fullmatch(r"\d+(?:-\d+)?", s) and any(not v for v, _ in linhas_tab):
                    # valor solto que sobrou depois da tabela ("12")
                    next(r for r in linhas_tab if not r[0])[0] = s
                elif lt:
                    texto = " ".join(prefixo + [lt[1]]).strip()
                    m2 = re.match(r"^([1-6]-[1-6])\s+(.*)$", lt[1])
                    if m2 and prefixo and re.search(r"Role 1d6:\s*$", prefixo[-1]):
                        texto = " ".join(prefixo) + "<br>" + lt[1]
                    linhas_tab.append([lt[0], texto])
                    prefixo = []
                elif linhas_tab and s[:1].islower():
                    linhas_tab[-1][1] += " " + s.lstrip("- ")
                elif len(s) < 400 and (not linhas_tab or vazios_seguidos <= 1) and len(prefixo) < 2:
                    prefixo.append(s.lstrip("- "))
                else:
                    break
                vazios_seguidos = 0
                j += 1
            if len(linhas_tab) < 2:
                i += 1
                continue
            # prefixo pendente pertence à linha anterior? (texto que veio depois do valor)
            if prefixo:
                j -= sum(1 for _ in prefixo)  # devolve as linhas não usadas
            tabela = [f"| {cab[0]} | {cab[1]} |", "| --- | --- |"]
            tabela += [f"| {v} | {txt.replace('|', '/')} |" for v, txt in linhas_tab]
            antes = [x for t_ in titulos_preservados for x in (t_, "")]
            linhas[i:j] = antes + tabela + [""]
            rel.append(f"[REVISAR] Pág. PDF {pagina_pdf}: tabela reconstruída '{cab[0]} | {cab[1]}' "
                       f"({len(linhas_tab)} linhas) - conferir valores e linhas de continuação")
            i += len(antes) + len(tabela) + 1


# ---------------------------------------------------------------------------
# 4. Marcadores de página dentro de tabelas
# ---------------------------------------------------------------------------

def avisar_tabelas_suspeitas(paginas, rel):
    """Não altera nada: só avisa (para revisão) tabelas com sinais de leitura
    desalinhada pelo Docling - coluna numérica com muitas células vazias, ou
    dois números na mesma célula ("49 50")."""
    for pagina_pdf, linhas in paginas:
        bloco = []
        for linha in linhas + [""]:
            if linha.startswith("|"):
                bloco.append(linha)
                continue
            if len(bloco) >= 4:
                dados = [[c.strip() for c in l.strip().strip("|").split("|")] for l in bloco[2:]]
                motivos = []
                for col in range(min(len(d) for d in dados)):
                    valores = [d[col] for d in dados]
                    cheios = [v for v in valores if v]
                    numericos = [v for v in cheios if re.fullmatch(r"[\d\s\-–]+", v)]
                    if cheios and len(numericos) >= 0.7 * len(cheios):
                        vazios = len(valores) - len(cheios)
                        if vazios >= max(2, 0.2 * len(valores)):
                            motivos.append(f"{vazios} células vazias numa coluna numérica")
                        if any(re.fullmatch(r"\d+\s+\d+", v) for v in cheios):
                            motivos.append("dois números na mesma célula")
                if motivos:
                    rel.append(f"[REVISAR] Pág. PDF {pagina_pdf}: tabela possivelmente desalinhada "
                               f"({'; '.join(sorted(set(motivos)))}): '{bloco[0][:60].strip()}…'")
            bloco = []


COLUNAS_TABELA = {"custo", "peso", "tamanho", "manob", "vel", "resistencia", "trip", "dano",
                  "alcance", "pa", "cdt", "tiros", "for", "min", "classe", "pgto", "item",
                  "aparar", "armadura", "rolagem", "efeito", "valor"}
RE_VALOR_SOLTO = re.compile(r"^(?:-\s+)?(?:[-+]?\$?\d[\d.,]*\s*(?:km/h|kg|K|\(\d+\)|\([A-Za-zÀ-ú]+\))?"
                            r"|\d+\+\d+|-)$")
MIN_VALORES_SOLTOS = 3     # Favores (pág. 62): "2", "3", "4" soltos entre parágrafos


def avisar_tabelas_nao_reconhecidas(paginas, rel):
    """Não altera nada: avisa páginas com sinais de tabela que o Docling leu como
    texto solto (cabeçalho de colunas fora de tabela, ou valores soltos em linhas
    próprias). Reconstruir a tabela fica para depois (PENDENCIAS.md)."""
    for pagina_pdf, linhas in paginas:
        motivos = []
        valores = 0
        for linha in linhas:
            t = linha.strip()
            if not t or t.startswith("|"):
                continue
            if RE_VALOR_SOLTO.match(t):
                valores += 1
                continue
            palavras = [normalizar(p).strip(".:") for p in re.sub(r"^#+\s*", "", t).split()]
            if re.match(r"(#|-\s|\*)", t) or ":" in t:
                continue          # títulos, listas e rótulos ("Armadura +5: …") não são cabeçalho de colunas
            if 2 <= len(palavras) <= 10 and sum(p in COLUNAS_TABELA for p in palavras) >= 2 \
                    and sum(p in COLUNAS_TABELA for p in palavras) >= 0.4 * len(palavras):
                motivos.append(f"cabeçalho de colunas fora de tabela: '{t[:50]}'")
        if valores >= MIN_VALORES_SOLTOS:
            motivos.append(f"{valores} valores soltos em linhas próprias")
        if motivos:
            rel.append(f"[REVISAR] Pág. PDF {pagina_pdf}: possível tabela não reconhecida "
                       f"({'; '.join(motivos[:3])})")


def linhas_de_secao_em_tabelas(md, rel):
    """Linha de tabela com o mesmo texto em todas as células ("Corpo a Corpo - Leves"
    repetido em cada coluna, célula mesclada no PDF) vira um subtítulo em negrito
    na primeira célula."""
    saida, n = [], 0
    for linha in md.split("\n"):
        if linha.startswith("|") and not re.match(r"^\|[\s:|-]+\|?$", linha):
            celulas = [c.strip() for c in linha.strip().strip("|").split("|")]
            if len(celulas) >= 2 and celulas[0] and len(set(celulas)) == 1:
                linha = f"| **{celulas[0]}** |" + " |" * (len(celulas) - 1)
                n += 1
        saida.append(linha)
    if n:
        rel.append(f"{n} linhas de seção em tabelas (célula mesclada repetida) viraram subtítulo em negrito")
    return "\n".join(saida)


def tirar_marcadores_de_tabelas(md):
    linhas = md.split("\n")
    saida, pendentes = [], []
    for k, linha in enumerate(linhas):
        if RE_MARCADOR.match(linha.strip()):
            ant = next((l for l in reversed(saida) if l.strip()), "")
            prox = next((l for l in linhas[k + 1:] if l.strip()), "")
            if ant.startswith("|") and prox.startswith("|"):
                pendentes.append(linha)
                continue
        if pendentes and not linha.startswith("|") and linha.strip():
            saida += [""] + pendentes + [""]
            pendentes = []
        saida.append(linha)
    saida += pendentes
    # remove cabeçalho repetido de tabela continuada (mesma linha de cabeçalho logo após a anterior)
    return "\n".join(saida)


# ---------------------------------------------------------------------------
# 5. Hifenização
# ---------------------------------------------------------------------------

def juntar_hifenizacao(md):
    # "palavra-\n\ncontinuação" ou "palavra-\n- continuação" (quebra de parágrafo/coluna)
    md = re.sub(r"([a-záéíóúâêôãõç])-\n+(?:-\s+(?:\d+(?:-\d+)?\s+)?)?([a-záéíóúâêôãõç])", r"\1\2", md)
    # "bra- vamente" dentro da linha
    md = re.sub(r"([a-záéíóúâêôãõç]{2})- ([a-záéíóúâêôãõç]{2,})", r"\1\2", md)
    return md


# ---------------------------------------------------------------------------
# 6. Caracteres estranhos (glifos de fontes de ícones e pontilhados de índice)
# ---------------------------------------------------------------------------

# medido nos 3 livros Deadlands/SWADE (2026-11-28):
#   "�����" (U+FFFD em sequência) = pontilhado do índice, às vezes precedido de \x08;
#   \x84, \x83 = ícone de marcador de lista ("- \x84 Texto"); \x90 = ícone antes de perícia
#   ("#### \x90ATLETISMO"); \x07 = ícone em lista de tabela; \x08 = separador do índice.
RE_PONTILHADO = re.compile(r"\x08?�{3,}")
RE_CONTROLE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")


def limpar_caracteres(md, rel):
    """Pontilhado de índice vira um espaço; códigos de controle (ícones de fontes
    especiais) somem. U+FFFD isolado (letra perdida) fica e vai para revisão."""
    n_pont = len(RE_PONTILHADO.findall(md))
    md = RE_PONTILHADO.sub(" ", md)
    n_ctrl = len(RE_CONTROLE.findall(md))
    md = RE_CONTROLE.sub(" ", md)
    if n_pont or n_ctrl:
        # espaços duplos criados pela troca ("- \x84 Texto" -> "- Texto"), sem mexer
        # no alinhamento de tabelas (linhas com "|") nem na indentação
        md = "\n".join(l if l.startswith("|") else re.sub(r"(?<=\S) {2,}(?=\S)", " ",
                       re.sub(r"^(#+|[-*]|>)\s{2,}", r"\1 ", l)).rstrip()
                       for l in md.split("\n"))
        md = re.sub(r"^(#+) +(?=\S)", r"\1 ", md, flags=re.M)
        rel.append(f"Caracteres estranhos: {n_pont} pontilhados de índice e "
                   f"{n_ctrl} ícones/códigos de controle removidos")
    sobras = [m.start() for m in re.finditer("�", md)]
    for pos in sobras[:20]:
        trecho = md[max(0, pos - 30):pos + 30].replace("\n", " ")
        rel.append(f"[REVISAR] caractere ilegível (�) no texto: '…{trecho}…'")
    if len(sobras) > 20:
        rel.append(f"[REVISAR] … mais {len(sobras) - 20} caracteres ilegíveis (�)")
    return md


# ---------------------------------------------------------------------------
# 7. Abas laterais (texto girado na borda: "CAPÍTULO 1", "TERRA DE NINGUÉM")
# ---------------------------------------------------------------------------

MIN_PAGINAS_LATERAL = 3   # texto girado repetido em 3+ páginas = aba; créditos girados aparecem em 1-2


def detectar_laterais(reader):
    """{página_pdf: {chave: texto}} dos textos girados 90° que se repetem em várias
    páginas (abas de capítulo na lateral). Medido: SWADE "CAPÍTULO 1" (32 págs.),
    Livro de Regras "TERRA DE NINGUÉM" (14), Compêndio "RELÍQUIAS" (9)."""
    from collections import defaultdict
    por_pagina = defaultdict(dict)
    paginas_de = defaultdict(set)
    for i, pagina in enumerate(reader.pages):
        trechos = []

        def visitor(texto, cm, tm, font_dict, font_size):
            t = (texto or "").strip()
            if not t:
                return
            a = tm[0] * cm[0] + tm[1] * cm[2]
            b = tm[0] * cm[1] + tm[1] * cm[3]
            if abs(a) < 1e-3 and abs(b) > 1e-3:      # base do texto na vertical
                trechos.append(t)

        try:
            pagina.extract_text(visitor_text=visitor)
        except Exception:
            continue
        for t in trechos + ([" ".join(trechos)] if len(trechos) > 1 else []):
            t = re.sub(r"\s+", " ", t).strip()
            if 3 <= len(t) <= 60:
                chave = compacto(t)
                por_pagina[i + 1][chave] = t
                paginas_de[chave].add(i + 1)
    return {p: {c: t for c, t in d.items() if len(paginas_de[c]) >= MIN_PAGINAS_LATERAL}
            for p, d in por_pagina.items()}


def remover_laterais(paginas, laterais, marcadores, rel):
    """Remove a linha inteira igual à aba lateral girada DAQUELA página. Um título
    só sai se não houver marcador do PDF com o mesmo texto nessa página (abertura
    de capítulo)."""
    if not laterais:
        return
    titulos_marcador = {(m["pagina_pdf"], compacto(m["titulo"])) for m in marcadores}
    removidas = {}
    for pagina_pdf, linhas in paginas:
        abas = laterais.get(pagina_pdf)
        if not abas:
            continue
        novas = []
        for linha in linhas:
            nucleo = re.sub(r"^#+\s+|^\*\*(.*)\*\*$", r"\1", linha.strip()).strip("* ")
            chave = compacto(nucleo)
            if chave in abas and not (RE_TITULO.match(linha.strip())
                                      and (pagina_pdf, chave) in titulos_marcador):
                removidas[abas[chave]] = removidas.get(abas[chave], 0) + 1
                continue
            novas.append(linha)
        linhas[:] = novas
    for texto, n in sorted(removidas.items()):
        rel.append(f"[REVISAR] aba lateral (texto girado na borda) removida {n}x: '{texto}'")


# ---------------------------------------------------------------------------
# 8. Parágrafos partidos (quebra de página ou de coluna)
# ---------------------------------------------------------------------------

MIN_CARACTERES_UNIR = 30
RE_FIM_ABERTO = re.compile(r"[a-zà-úA-ZÀ-Ú0-9,]$")
RE_INICIO_MINUSCULO = re.compile(r"^[a-zà-ú]")
RE_ESTRUTURA = re.compile(r"^(#|\||-\s|\*\s|\d+[.)]\s|>|!\[|`|<|\$\$|---)")


def _paragrafo_comum(bloco):
    return "\n" not in bloco.strip() and not RE_ESTRUTURA.match(bloco.strip())


TRECHO_CONFERENCIA = 20     # caracteres (compactos) do fim de A e do início de B procurados no PDF
MAX_DISTANCIA_UNIAO = 250   # B tem de começar até aqui depois do fim de A no texto do PDF
                            # (folga para cabeçalho/rodapé/número de página entre as duas partes)


def _texto_compacto_pdf(reader):
    partes = []
    for pagina in reader.pages:
        try:
            partes.append(compacto(pagina.extract_text() or ""))
        except Exception:
            partes.append("")
    return "".join(partes)


def _vizinhos_no_pdf(texto_pdf, fim_a, inicio_b):
    """O fim de A é seguido de perto pelo início de B no texto do PDF? Evita unir
    pedaços que o Docling tirou de ordem (ex.: SWADE "Pequenino", texto em volta
    de figura). Sem achar o trecho, não une."""
    a = compacto(fim_a)[-TRECHO_CONFERENCIA:]
    b = compacto(inicio_b)[:TRECHO_CONFERENCIA]
    if len(a) < 8 or len(b) < 4:
        return False
    pos = texto_pdf.find(a)
    while pos >= 0:
        fim = pos + len(a)
        if texto_pdf.find(b, fim, fim + MAX_DISTANCIA_UNIAO + len(b)) >= 0:
            return True
        pos = texto_pdf.find(a, pos + 1)
    return False


def unir_paragrafos(md, rel, texto_pdf=None):
    """Junta parágrafo terminado sem pontuação final ("…um grupo de") com o
    seguinte começado em minúscula ("bandidos …"), mesmo com marcador de página
    no meio. Os marcadores pulados vão para DEPOIS do parágrafo unido: a página
    citada continua sendo a do início do parágrafo. Quadros (⟦Qn⟧) só se unem
    dentro do mesmo quadro."""
    blocos = re.split(r"\n{2,}", md)
    saida, n, entre_paginas, juntas, recusadas = [], 0, 0, [], []
    i = 0
    while i < len(blocos):
        atual = blocos[i]
        while True:
            m_q = RE_MARCA_QUADRO.search(atual)
            texto = RE_MARCA_QUADRO.sub("", atual).rstrip()
            ultima = texto.split("\n")[-1]
            # parágrafo comum, ou lista cujo ÚLTIMO item ficou aberto
            # ("- AGWÉ: … Aqueles que são conduzidos" + "por Agwé são melancólicos…")
            lista = all(re.match(r"-\s", l) for l in texto.split("\n"))
            if not ((_paragrafo_comum(texto) or lista) and len(ultima) >= MIN_CARACTERES_UNIR
                    and RE_FIM_ABERTO.search(ultima)):
                break
            j, marcadores = i + 1, []
            while j < len(blocos) and RE_MARCADOR.match(blocos[j].strip()):
                marcadores.append(blocos[j].strip())
                j += 1
            if j >= len(blocos):
                break
            prox = blocos[j]
            m_q2 = RE_MARCA_QUADRO.search(prox)
            prox_texto = RE_MARCA_QUADRO.sub("", prox).strip()
            mesmo_quadro = (m_q.group(1) if m_q else None) == (m_q2.group(1) if m_q2 else None)
            if not (mesmo_quadro and _paragrafo_comum(prox_texto)
                    and RE_INICIO_MINUSCULO.match(prox_texto)):
                break
            if texto_pdf is not None and not _vizinhos_no_pdf(texto_pdf, ultima, prox_texto):
                recusadas.append(f"  …{ultima[-45:]} ⟂ {prox_texto[:45]}…")
                break
            atual = texto + " " + prox.strip()
            n += 1
            juntas.append(f"  …{ultima[-45:]} ⟂ {prox_texto[:45]}…"
                          + (f" (através de {marcadores[0].strip('`')})" if marcadores else ""))
            if marcadores:
                entre_paginas += 1
                blocos[j + 1:j + 1] = marcadores      # reaparecem logo após o parágrafo unido
            i = j
        saida.append(atual)
        i += 1
    if n:
        rel.append(f"[REVISAR] {n} parágrafos partidos foram unidos ({entre_paginas} através de "
                   "quebra de página; o marcador de página foi para depois do parágrafo):")
        rel.extend(juntas)
    if recusadas:
        rel.append(f"[REVISAR] {len(recusadas)} possíveis parágrafos partidos NÃO foram unidos "
                   "(no PDF as partes não estão em sequência; pode ser texto fora de ordem):")
        rel.extend(recusadas)
    return "\n\n".join(saida)


RE_ITEM = re.compile(r"^(\s*(?:> )?)[-*]\s+(.*)$")
MIN_CARACTERES_ITEM = 15   # "- Tamanho 2: Gado pesa mais de meia" (35); "- 2" de tabela desmontada fica de fora


def unir_itens_partidos(md, rel, texto_pdf=None):
    """Junta o item de lista terminado sem pontuação ("- Armadura +4: A barata tem uma")
    com o item SEGUINTE começado em minúscula ("- concha dura."), que é a continuação
    partida pelo Docling. Item seguinte em maiúscula não é unido: "…ou" + "Escolher uma
    Vantagem" são opções diferentes. Mesma trava do PDF de unir_paragrafos."""
    linhas = md.split("\n")
    saida, juntas, recusadas = [], [], []
    for linha in linhas:
        ant = saida[-1] if saida else ""
        m_a, m_b = RE_ITEM.match(ant), RE_ITEM.match(linha)
        if (m_a and m_b and m_a.group(1) == m_b.group(1)
                and len(m_a.group(2)) >= MIN_CARACTERES_ITEM
                and RE_FIM_ABERTO.search(m_a.group(2).rstrip())
                and RE_INICIO_MINUSCULO.match(m_b.group(2))
                and not RE_MARCA_QUADRO.search(ant + linha)):
            fim, inicio = m_a.group(2).rstrip(), m_b.group(2).strip()
            if texto_pdf is not None and not _vizinhos_no_pdf(texto_pdf, fim, inicio):
                recusadas.append(f"  …{fim[-45:]} ⟂ {inicio[:45]}…")
            else:
                saida[-1] = ant.rstrip() + " " + inicio
                juntas.append(f"  …{fim[-45:]} ⟂ {inicio[:45]}…")
                continue
        saida.append(linha)
    if juntas:
        rel.append(f"[REVISAR] {len(juntas)} itens de lista partidos foram unidos ao item anterior:")
        rel.extend(juntas)
    if recusadas:
        rel.append(f"[REVISAR] {len(recusadas)} possíveis itens de lista partidos NÃO foram unidos "
                   "(no PDF as partes não estão em sequência):")
        rel.extend(recusadas)
    return "\n".join(saida)


# ---------------------------------------------------------------------------
# Pós-processamento completo
# ---------------------------------------------------------------------------

def pos_processar(md, caminho_pdf, offset, sem_marcadores=False, manter_repetidos=False):
    reader = PdfReader(str(caminho_pdf))
    rel = []
    md = limpar_caracteres(md, rel)
    marcadores = [] if sem_marcadores else ler_marcadores(reader)
    paginas = dividir_em_paginas(md, offset)
    if not manter_repetidos:
        # antes dos títulos: a marca d'água pode vir grudada num título ou parágrafo
        remover_repetidos(paginas, detectar_repetidos(reader), rel)
        remover_laterais(paginas, detectar_laterais(reader), marcadores, rel)

    fontes = Fontes(reader)
    fontes.preparar_ranking(paginas)
    if marcadores:
        rel.append(f"{len(marcadores)} marcadores lidos do PDF; tamanho de fonte usado para os demais títulos.")
    else:
        rel.append("Sem marcadores no PDF: níveis de título inferidos pelo tamanho da fonte "
                   f"({len(fontes.niveis_por_rank)} tamanhos de título detectados).")
    corrigir_titulos(paginas, marcadores, fontes, rel)
    if marcadores:
        inserir_titulos_ausentes(paginas, marcadores, reader, rel)

    reconstruir_tabelas(paginas, rel)
    avisar_tabelas_suspeitas(paginas, rel)
    avisar_tabelas_nao_reconhecidas(paginas, rel)
    md = juntar_paginas(paginas, offset)
    md = tirar_marcadores_de_tabelas(md)
    md = linhas_de_secao_em_tabelas(md, rel)
    md = juntar_hifenizacao(md)
    md = re.sub(r"\n{3,}", "\n\n", md)
    texto_pdf = _texto_compacto_pdf(reader)
    md = unir_itens_partidos(md, rel, texto_pdf)
    md = unir_paragrafos(md, rel, texto_pdf)
    return md, rel


# ---------------------------------------------------------------------------
# Conversão com Docling (mesma configuração do converter.py original)
# ---------------------------------------------------------------------------

PROMPT_TRIAGEM = (
    "Analise esta imagem com atenção. "
    "Se ela contiver texto legível (parágrafos, tabelas, quadros, listas ou diagramas com palavras), "
    "transcreva TODO o texto visível na ordem correta de leitura em Markdown, mesmo que haja ilustrações junto. "
    "Ignore palavras ou pedaços de palavras cortados nas bordas da imagem: eles pertencem ao texto da página ao redor, não à imagem. "
    "Responda APENAS com a palavra DESENHO somente se a imagem for puramente uma ilustração, foto ou arte sem texto relevante para leitura."
)


TENTATIVAS_OLLAMA = 3   # nova tentativa (com espera de 5 s, 15 s) se o Ollama falhar


def _chamar_ollama(conteudo, max_tokens=2500):
    """Chama o Ollama (API compatível com OpenAI) com novas tentativas.
    Na última falha, a exceção sobe para quem chamou."""
    import time
    payload = {"model": MODELO, "messages": [{"role": "user", "content": conteudo}],
               "max_tokens": max_tokens}
    for tentativa in range(TENTATIVAS_OLLAMA):
        try:
            req = urllib.request.Request(
                f"{OLLAMA}/v1/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                dados = json.loads(resp.read().decode("utf-8"))
                return dados["choices"][0]["message"]["content"].strip()
        except Exception as erro:
            if tentativa == TENTATIVAS_OLLAMA - 1:
                raise
            espera = 5 if tentativa == 0 else 15
            print(f"Aviso: Ollama falhou ({erro}); nova tentativa em {espera} s...", flush=True)
            time.sleep(espera)


def consultar_ollama_imagem(pil_image, prompt, modelo=None):
    global MODELO
    anterior = MODELO
    MODELO = modelo or MODELO
    try:
        buffer = io.BytesIO()
        pil_image.save(buffer, format="PNG")
        img_b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
        return _chamar_ollama([
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{img_b64}"}},
        ])
    finally:
        MODELO = anterior


def consultar_ollama_texto(prompt, max_tokens=400):
    return _chamar_ollama([{"type": "text", "text": prompt}], max_tokens=max_tokens)


MIN_LADO_PX = 48          # imagens menores que isso (em qualquer lado) são ornamentos
MIN_AREA_PAGINA = 0.003   # ... ou que ocupam menos de 0,3% da página
MIN_TEXTO_TRANSCRICAO = 30  # transcrição mais curta que isso = legenda; mantém a imagem
REPETICOES_ORNAMENTO = 4    # a mesma imagem em 4+ lugares = moldura/cabeçalho: um arquivo só


def eh_transcricao_valida(texto):
    """True se o texto do modelo é uma transcrição de verdade. False para
    'DESENHO', respostas vazias/curtas (legendas) e fragmentos de palavras
    cortadas na borda da imagem ("ing, but, m a, ave...")."""
    texto = (texto or "").strip()
    if not texto or "DESENHO" in texto.upper()[:40] or len(texto) < MIN_TEXTO_TRANSCRICAO:
        return False
    palavras = re.findall(r"\w+", texto)
    if len(palavras) < 5:
        return False
    if sum(1 for p in palavras if len(p) <= 3) / len(palavras) > 0.5:
        return False
    linhas = [l for l in texto.splitlines() if l.strip()]
    if len(linhas) > 4 and sum(len(l.strip()) for l in linhas) / len(linhas) < 12:
        return False
    return True


def _descricao(picture):
    try:
        if picture.meta and picture.meta.description:
            return (picture.meta.description.text or "").strip()
    except AttributeError:
        pass
    try:  # versões antigas do docling-core
        for anotacao in picture.annotations or []:
            texto = getattr(anotacao, "text", "")
            if texto:
                return texto.strip()
    except AttributeError:
        pass
    return ""


def _area_relativa(picture, doc):
    try:
        prov = picture.prov[0]
        pagina = doc.pages[prov.page_no].size
        bbox = prov.bbox
        return abs((bbox.r - bbox.l) * (bbox.t - bbox.b)) / (pagina.width * pagina.height)
    except Exception:
        return 1.0


def _limpar_descricao(picture):
    try:
        if picture.meta is not None:
            picture.meta.description = None
    except Exception:
        pass
    try:
        picture.annotations = []
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Faixas de título (títulos desenhados como imagem)
# ---------------------------------------------------------------------------
# Muitos livros desenham os títulos de capítulo e de seção como arte ("COMEÇANDO",
# "CAPÍTULO UM / PERSONAGENS", "ANCESTRALIDADES"). O Docling os trata como figura
# e o título some do texto. Uma figura é considerada faixa de título quando:
#   (a) o OCR (rapidocr) lê nela só um texto curto e nítido, e
#   (b) o MESMO modelo de faixa (tamanho ±8%) se repete em 3+ figuras com texto
#       curto no livro, ou o texto lido corresponde a um marcador da mesma página.
# Logotipos, placas e citações aparecem uma vez só e continuam como imagem.
# A figura é trocada pelo título em texto; o nível vem do marcador (se houver)
# ou do tamanho da faixa (grande = capítulo, "#"; pequena = seção, "##").

MIN_REPETICOES_FAIXA = 3
TOLERANCIA_FAIXA = 0.08          # variação de largura/altura dentro do mesmo modelo
AREA_FAIXA_CAPITULO = 0.10       # faixa com 10%+ da página = abertura de capítulo
MAX_CARACTERES_FAIXA = 60
NOTA_MIN_OCR = 0.9
PROPORCAO_MIN_FAIXA = 2.5        # largura/altura mínima de faixa lida só por OCR, sem marcador
FAIXAS_RELATORIO = []
_OCR = []


def _ocr():
    if not _OCR:
        try:
            from rapidocr import RapidOCR
            _OCR.append(RapidOCR(params={"Global.log_level": "error"}))
        except Exception as erro:
            print(f"  Aviso: OCR indisponível ({erro}); títulos desenhados ficam como imagem.")
            _OCR.append(None)
    return _OCR[0]


_CACHE_OCR = {}


def ocr_linhas(img):
    """[(texto, nota)] lidos por OCR (com cache por imagem), ou None sem OCR instalado."""
    motor = _ocr()
    if motor is None:
        return None
    if id(img) in _CACHE_OCR:
        return _CACHE_OCR[id(img)][1]
    import numpy as np
    try:
        r = motor(np.array(img.convert("RGB")))
        linhas = list(zip(r.txts or (), r.scores or ()))
    except Exception:
        linhas = []
    _CACHE_OCR[id(img)] = (img, linhas)   # guarda img: o id não pode ser reaproveitado
    return linhas


def texto_de_faixa(img, bruto=False):
    """Texto curto e nítido lido por OCR, ou "" se a imagem não parece um título.
    bruto=True: todo o texto lido, sem filtros."""
    linhas = ocr_linhas(img)
    if not linhas:
        return ""
    if bruto:
        return " ".join(t for t, _ in linhas)
    pedacos = [t.strip() for t, s in linhas
               if s >= NOTA_MIN_OCR and sum(c.isalpha() for c in t) >= 2]
    # "CRIANDO H" + "HERÓIS E HEROÍNAS": letra solta repetida no início do pedaço seguinte
    for k in range(len(pedacos) - 1):
        m = re.search(r"\s(\w)$", pedacos[k])
        if m and pedacos[k + 1].startswith(m.group(1)):
            pedacos[k] = pedacos[k][:m.start()]
    texto = " ".join(pedacos)
    texto = re.sub(r"(?<=\s)0(?=\s)|^0(?=\s)", "O", texto)       # "PARA 0 OESTE" -> "PARA O OESTE"
    if not texto or len(texto) > MAX_CARACTERES_FAIXA or len(pedacos) > 3:
        return ""
    if sum(c.isalpha() for c in texto) < 4 or re.search(r"[\"“”.!?,;]", texto):
        return ""   # citações e frases não são títulos
    return texto


# ---------------------------------------------------------------------------
# Leitura das figuras: OCR, modelo ou os dois (--imagens=auto|ocr|modelo)
# ---------------------------------------------------------------------------
# auto   : o OCR faz a triagem. Sem texto legível = desenho (sem consultar o modelo);
#          com bastante texto = o modelo transcreve, e o OCR confere a transcrição.
# ocr    : nunca consulta o modelo; imagens com texto são transcritas pelo OCR.
# modelo : comportamento antigo, o modelo (via Docling) analisa todas as figuras.
# Títulos sobre imagem (detectar_faixas) funcionam nos três modos.

LEITURA_IMAGENS = "auto"
MIN_LETRAS_TEXTO_OCR = 40      # menos letras legíveis que isso = desenho (placa, logotipo, assinatura)
NOTA_MIN_TRIAGEM = 0.8
MIN_CONFERENCIA_OCR = 0.5      # fração das palavras do OCR que devem estar na transcrição do modelo


def _letras_ocr(linhas):
    return sum(sum(c.isalpha() for c in t) for t, s in linhas if s >= NOTA_MIN_TRIAGEM)


def _conferencia(ocr, transcricao):
    """Fração das palavras (4+ letras) lidas pelo OCR que aparecem na transcrição."""
    palavras = {normalizar(p) for t, s in ocr if s >= NOTA_MIN_TRIAGEM for p in t.split() if len(p) >= 4}
    palavras.discard("")
    if not palavras:
        return 1.0
    alvo = normalizar(transcricao)
    return sum(1 for p in palavras if p in alvo) / len(palavras)


def ler_imagem(img, estat, pagina=None, descricao_docling=""):
    """Transcrição em Markdown, ou "DESENHO". Escolhe OCR e/ou modelo conforme LEITURA_IMAGENS."""
    def modelo():
        if descricao_docling:
            return descricao_docling
        try:
            resp = consultar_ollama_imagem(img, PROMPT_TRIAGEM)
            estat["consultas ao modelo"] = estat.get("consultas ao modelo", 0) + 1
            return resp
        except Exception as erro:
            print(f"  Aviso: falha ao consultar o modelo (pág. PDF {pagina}): {erro}")
            return ""

    if LEITURA_IMAGENS == "modelo":
        return modelo()
    linhas = ocr_linhas(img)
    if linhas is None:               # OCR não instalado: volta ao modelo
        return modelo() if LEITURA_IMAGENS == "auto" else "DESENHO"
    if _letras_ocr(linhas) < MIN_LETRAS_TEXTO_OCR:
        estat["desenhos pelo OCR (sem modelo)"] = estat.get("desenhos pelo OCR (sem modelo)", 0) + 1
        return "DESENHO"
    if LEITURA_IMAGENS == "ocr":
        estat["transcritas pelo OCR"] = estat.get("transcritas pelo OCR", 0) + 1
        FAIXAS_RELATORIO.append(f"[REVISAR] Pág. PDF {pagina}: imagem transcrita só por OCR (confira acentos)")
        return "\n\n".join(t.strip() for t, s in linhas if s >= NOTA_MIN_TRIAGEM)
    resp = modelo()
    if eh_transcricao_valida(resp):
        nota = _conferencia(linhas, resp)
        if nota < MIN_CONFERENCIA_OCR:
            FAIXAS_RELATORIO.append(f"[REVISAR] Pág. PDF {pagina}: transcrição do modelo difere do OCR "
                                    f"({nota:.0%} das palavras conferem): possível alucinação")
    return resp


def _texto_pdf_na_figura(reader, picture, doc):
    """Linhas de texto real do PDF dentro da caixa da figura, em ordem de leitura."""
    return [l["texto"] for l in _linhas_pdf_na_figura(reader, picture, doc)]


def _linhas_pdf_na_figura(reader, picture, doc):
    """[{texto, x, col, y_neg}] das linhas do PDF dentro da caixa da figura."""
    try:
        prov = picture.prov[0]
        altura = doc.pages[prov.page_no].size.height
        bb = prov.bbox.to_bottom_left_origin(page_height=altura)
        pagina = reader.pages[prov.page_no - 1]
    except Exception:
        return []
    caixa = (bb.l, bb.b, bb.r, bb.t)
    meio = (bb.l + bb.r) / 2
    try:
        largura_pg = float(pagina.mediabox.width)
    except Exception:
        largura_pg = 0
    linhas = {}

    def visitor(texto, cm, tm, font_dict, font_size):
        t = (texto or "").strip()
        if not t:
            return
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        if _dentro(x, y, caixa):
            # caixa larga sobre duas colunas: lê a coluna da esquerda inteira antes da direita
            col = 1 if largura_pg and caixa[2] - caixa[0] > 0.45 * largura_pg and x >= meio - 5 else 0
            linhas.setdefault((col, -round(y)), []).append((x, t))

    try:
        pagina.extract_text(visitor_text=visitor)
    except Exception:
        return []
    return [{"texto": " ".join(t for _, t in sorted(v)), "x": min(x for x, _ in v),
             "col": col, "y_neg": y_neg} for (col, y_neg), v in sorted(linhas.items())]


def _formatar_texto_real(linhas, repetidas=()):
    """Junta as linhas do PDF em parágrafos: novo parágrafo no recuo da 1ª linha, num
    salto vertical maior que o normal e em volta de títulos (linha curta em maiúsculas)."""
    linhas = [l for l in linhas if re.search(r"[^\W\d_]", l["texto"])
              and not any(_chave_repetida(l["texto"]) in c or c in _chave_repetida(l["texto"])
                          for c in repetidas)]
    if not linhas:
        return ""
    margem = {}
    for l in linhas:
        margem[l["col"]] = min(margem.get(l["col"], l["x"]), l["x"])
    saltos = sorted(b["y_neg"] - a["y_neg"] for a, b in zip(linhas, linhas[1:])
                    if a["col"] == b["col"] and b["y_neg"] > a["y_neg"])
    normal = saltos[len(saltos) // 2] if saltos else 0

    def eh_titulo(t):
        letras = [c for c in t if c.isalpha()]
        return len(t) <= 40 and bool(letras) and all(c.isupper() for c in letras) and not t.endswith(".")

    blocos, atual, ant = [], [], None
    for l in linhas:
        t = l["texto"]
        novo = (ant is None or eh_titulo(t) or eh_titulo(ant["texto"])
                # recuo só conta depois de fim de frase: texto que contorna a arte muda de margem
                or (l["x"] > margem[l["col"]] + 4 and re.search(r"[.!?:”\"]$", ant["texto"]))
                or (l["col"] == ant["col"] and normal and l["y_neg"] - ant["y_neg"] > 1.6 * normal))
        if novo and atual:
            blocos.append(atual)
            atual = []
        atual.append(t)
        ant = l
    if atual:
        blocos.append(atual)
    saida = []
    for b in blocos:
        texto = " ".join(b)
        texto = re.sub(r"(\w)- (\w)", lambda m: m.group(1) + m.group(2), texto)   # "dese- jar"
        texto = re.sub(r"\s+", " ", texto).strip()
        saida.append(f"## {texto}" if len(b) == 1 and eh_titulo(texto) else texto)
    return "\n\n".join(saida)


def detectar_faixas(imagens, doc, caminho_pdf=None):
    """{índice da figura: (nível, título)} para as figuras que são faixas de título."""
    marcadores = []
    if caminho_pdf:
        try:
            marcadores = ler_marcadores(PdfReader(str(caminho_pdf)))
        except Exception:
            pass
    reader = PdfReader(str(caminho_pdf)) if caminho_pdf else None
    try:
        repetidas = [c for _, c, _, _ in detectar_repetidos(reader)] if reader else []
    except Exception:
        repetidas = []
    exportados = {}   # textos que o Docling já exportou, por página (não duplicar)
    for item, _ in doc.iterate_items():
        if getattr(item, "text", None) and item.prov:
            exportados.setdefault(item.prov[0].page_no, set()).add(compacto(item.text))
    cand, faixas, textos_reais = {}, {}, {}
    for k, (picture, img, _h) in enumerate(imagens):
        if img is None or min(img.size) < MIN_LADO_PX:
            continue
        # 1º: texto REAL do PDF dentro da figura (título em fonte decorativa sobre arte),
        # sem cabeçalhos corridos, marcas d'água e números de página que caiam na caixa
        reais = _texto_pdf_na_figura(reader, picture, doc) if reader else []
        reais = [l for l in reais if re.search(r"[^\W\d_]", l)
                 and not any(_chave_repetida(l) in c or c in _chave_repetida(l) for c in repetidas)]
        letras = sum(c.isalpha() for l in reais for c in l)
        if letras >= MIN_LETRAS_TEXTO_OCR:
            # texto real que o Docling engoliu na figura (parágrafo, balão de fala):
            # sai o texto do PDF, nunca uma transcrição da imagem
            pagina = picture.prov[0].page_no
            ja = sum(1 for l in reais if any(compacto(l) in e for e in exportados.get(pagina, ())))
            if ja < 0.5 * len(reais):
                faltam = [l for l in _linhas_pdf_na_figura(reader, picture, doc)
                          if not any(compacto(l["texto"]) in e for e in exportados.get(pagina, ()))]
                texto_real = _formatar_texto_real(faltam, repetidas)
                if texto_real:
                    textos_reais[k] = texto_real
        if len(reais) > 5 or len(" ".join(reais)) > 2 * MAX_CARACTERES_FAIXA:
            continue   # muito texto real sobre a imagem: quadro/balão, não título (e nada de OCR)
        if len(reais) > 1:
            # texto escondido sob a arte (ex.: cabeçalho coberto pela faixa): o OCR só
            # confirma quais linhas reais estão visíveis; o título sai do texto do PDF
            visivel = compacto(texto_de_faixa(img, bruto=True))
            if visivel:
                vistas = [l for l in reais if compacto(l) and compacto(l) in visivel]
                reais = vistas or reais
        if reais:
            texto = re.sub(r"\s+", " ", " ".join(reais)).strip()
            pagina = picture.prov[0].page_no
            if (len(texto) <= MAX_CARACTERES_FAIXA and len(reais) <= 3
                    and sum(c.isalpha() for c in texto) >= 3
                    and not texto[0].islower() and not re.search(r"[.,;:!?\"”]$", texto)
                    and compacto(texto) not in exportados.get(pagina, set())
                    # caixa da figura pegou só a 1ª linha de um título já exportado
                    # (Livro de Regras PDF 19: "ARQUÉTIPOS DO" de "…DO VELHO OESTE")
                    and not any(e.startswith(compacto(texto)) and len(e) <= 2 * MAX_CARACTERES_FAIXA
                                for e in exportados.get(pagina, ()))):
                mk = next((m for m in marcadores if m["pagina_pdf"] in (pagina, pagina + 1)
                           and parecido(texto, m["titulo"])), None)
                nivel = mk["nivel"] if mk else (1 if _area_relativa(picture, doc) >= AREA_FAIXA_CAPITULO else 2)
                faixas[k] = (nivel, texto)
                textos_reais.pop(k, None)   # era só o título (o resto é texto escondido sob a arte)
                FAIXAS_RELATORIO.append(f"Pág. PDF {pagina}: título sobre imagem, texto do PDF  "
                                        f"'{'#' * nivel} {texto}'" + (f" (marcador '{mk['titulo']}')" if mk else ""))
            continue   # há texto real: nunca usar OCR nesta figura
        # 2º: imagem sem texto no PDF -> OCR
        texto = texto_de_faixa(img)
        if texto:
            cand[k] = (img.size, texto)
    for k, ((w, h), texto) in cand.items():
        iguais = sum(1 for (w2, h2), _ in cand.values()
                     if abs(w2 - w) <= TOLERANCIA_FAIXA * w and abs(h2 - h) <= TOLERANCIA_FAIXA * h)
        picture = imagens[k][0]
        try:
            pagina = picture.prov[0].page_no
        except Exception:
            pagina = None
        mk = next((m for m in marcadores
                   if m["pagina_pdf"] in (pagina, (pagina or 0) + 1) and parecido(texto, m["titulo"])), None)
        if iguais < MIN_REPETICOES_FAIXA and not mk:
            continue
        # sem marcador, só faixas largas viram título: placas ("WELCOME TO DODGE", 2:1) e
        # logotipos quadrados (ferrovias do Livro de Regras) se repetem, mas não são títulos
        if not mk and (w / h < PROPORCAO_MIN_FAIXA or texto[0].islower() or "-" in texto):
            continue
        nivel = mk["nivel"] if mk else (1 if _area_relativa(picture, doc) >= AREA_FAIXA_CAPITULO else 2)
        faixas[k] = (nivel, texto)
        origem = f"marcador '{mk['titulo']}'" if mk else f"modelo de faixa repetido {iguais}x"
        FAIXAS_RELATORIO.append(f"Pág. PDF {pagina}: título desenhado lido por OCR  "
                                f"'{'#' * nivel} {texto}' ({origem})")
    for k, texto in textos_reais.items():
        FAIXAS_RELATORIO.append(f"[REVISAR] Pág. PDF {imagens[k][0].prov[0].page_no}: texto do PDF "
                                f"engolido por figura, recuperado (confira parágrafos): '{texto[:60]}...'")
    return faixas, textos_reais


MAX_LADO_ORNAMENTO_QUADRO = 100   # px (escala 2): cantos de moldura medidos 80-90 px;
                                  # logotipos/código de barras dos créditos 110-115 px (e têm texto)
MAX_LETRAS_ORNAMENTO = 2          # ornamento não tem texto legível pelo OCR
_READER_QUADROS = {}


def _ornamento_de_quadro(picture, img, doc, caminho_pdf, cache):
    """Enfeite de canto/borda de quadro (ex.: arabescos do "Efeito Morgana"): imagem
    pequena, sem texto, com o centro dentro (ou na borda) de um fundo de quadro.
    Sem caixa de fundo no PDF ou sem OCR, não decide (mantém a imagem)."""
    if not caminho_pdf or max(img.size) > MAX_LADO_ORNAMENTO_QUADRO:
        return False
    try:
        prov = picture.prov[0]
        p = prov.page_no
        bb = prov.bbox.to_bottom_left_origin(page_height=doc.pages[p].size.height)
    except Exception:
        return False
    if p not in cache:
        reader = _READER_QUADROS.get(str(caminho_pdf))
        if reader is None:
            reader = _READER_QUADROS[str(caminho_pdf)] = PdfReader(str(caminho_pdf))
        try:
            cache[p] = _caixas_de_fundo(reader.pages[p - 1])
        except Exception:
            cache[p] = []
    cx, cy = (bb.l + bb.r) / 2, (bb.b + bb.t) / 2
    if not any(_dentro(cx, cy, c, folga=15) for c in cache[p]):
        return False
    linhas = ocr_linhas(img)
    if linhas is None:
        return False
    return _letras_ocr(linhas) <= MAX_LETRAS_ORNAMENTO


def tratar_ilustracoes(doc, pasta_imagens, ImageRef, embutidas=None, caminho_pdf=None):
    embutidas = embutidas or {}
    """Decide, para cada imagem, entre: salvar o desenho, usar a transcrição
    ou ignorar (ornamento). Na dúvida, a imagem é mantida."""
    import hashlib

    estat = {"salvas": 0, "transcritas": 0, "ornamentos ignorados": 0,
             "duplicadas reaproveitadas": 0, "sem imagem": 0}
    transcricoes = {}
    por_hash = {}
    contador = 0

    # 1ª passada: conta repetições (molduras, cabeçalhos, vinhetas)
    imagens = []
    for picture in doc.pictures:
        try:
            img = picture.get_image(doc)
        except Exception:
            img = None
        h = hashlib.md5(img.tobytes()).hexdigest() if img else None
        imagens.append((picture, img, h))
        if h:
            por_hash.setdefault(h, {"n": 0, "arquivo": None})["n"] += 1

    faixas, textos_reais = detectar_faixas(imagens, doc, caminho_pdf)
    caixas_fundo = {}     # cache por página: caixas de fundo de quadro (pypdf)

    for k, (picture, img, h) in enumerate(imagens):
        if img is None:
            picture.image = None
            estat["sem imagem"] += 1
            continue
        if k in faixas:
            nivel, titulo = faixas[k]
            _limpar_descricao(picture)
            chave = f"__transcricao_{k:05d}__"
            transcricoes[chave] = "#" * nivel + " " + titulo
            picture.image = ImageRef(mimetype="image/png", dpi=144,
                                     size={"width": img.size[0], "height": img.size[1]}, uri=Path(chave))
            estat["títulos desenhados"] = estat.get("títulos desenhados", 0) + 1
            continue
        largura, altura = img.size
        if min(largura, altura) < MIN_LADO_PX or _area_relativa(picture, doc) < MIN_AREA_PAGINA:
            picture.image = None
            estat["ornamentos ignorados"] += 1
            continue
        if _ornamento_de_quadro(picture, img, doc, caminho_pdf, caixas_fundo):
            picture.image = None
            estat["ornamentos de quadro ignorados"] = estat.get("ornamentos de quadro ignorados", 0) + 1
            continue

        try:
            pagina_rel = picture.prov[0].page_no
        except Exception:
            pagina_rel = None
        if k in textos_reais:
            descricao = "DESENHO"          # o texto vem do PDF (abaixo); a imagem fica como arte
            estat["texto real recuperado"] = estat.get("texto real recuperado", 0) + 1
        else:
            descricao = ler_imagem(img, estat, pagina_rel, _descricao(picture))

        _limpar_descricao(picture)   # a descrição não deve ir para a saída ("DESENHO" solto)
        eh_desenho = not eh_transcricao_valida(descricao)
        try:
            pagina_fig = picture.prov[0].page_no
        except Exception:
            pagina_fig = None
        original = casar_embutida(embutidas, pagina_fig, img)
        if eh_desenho and original is not None:
            img = original                       # ilustração original do PDF, sem recorte da página
            estat["trocadas pela original do PDF"] = estat.get("trocadas pela original do PDF", 0) + 1
        if eh_desenho:
            info = por_hash[h]
            if info["arquivo"] and info["n"] >= REPETICOES_ORNAMENTO:
                nome = info["arquivo"]
                estat["duplicadas reaproveitadas"] += 1
            else:
                contador += 1
                nome = f"ilustracao_{contador:03d}.png"
                pasta_imagens.mkdir(parents=True, exist_ok=True)
                _para_png(img).save(pasta_imagens / nome, format="PNG")
                info["arquivo"] = nome
                estat["salvas"] += 1
            uri = Path(f"{pasta_imagens.name}/{nome}")
            if k in textos_reais:
                chave = f"__transcricao_{k:05d}__"
                link = urllib.parse.quote(uri.as_posix())
                transcricoes[chave] = f"![Image]({link})\n\n{textos_reais[k]}"
                uri = Path(chave)
            picture.image = ImageRef(mimetype="image/png", dpi=144,
                                     size={"width": largura, "height": altura}, uri=uri)
        else:
            chave = f"__transcricao_{k:05d}__"
            transcricoes[chave] = descricao
            picture.image = ImageRef(mimetype="image/png", dpi=144,
                                     size={"width": largura, "height": altura}, uri=Path(chave))
            estat["transcritas"] += 1
    return contador, transcricoes, estat


def verificar_modelo():
    """Para a conversão se o modelo de visão não existir no Ollama
    (sem isso, todas as descrições voltam vazias e as imagens se perdem)."""
    try:
        with urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=10) as resp:
            nomes = [m["name"] for m in json.loads(resp.read().decode("utf-8"))["models"]]
    except Exception as erro:
        print(f"Erro: não foi possível falar com o Ollama em {OLLAMA}: {erro}")
        sys.exit(1)
    if MODELO not in nomes and f"{MODELO}:latest" not in nomes:
        print(f"Erro: o modelo '{MODELO}' não existe no Ollama.")
        print("Modelos disponíveis: " + ", ".join(nomes))
        print('Use --modelo=NOME, por exemplo: --modelo=gemma:gen')
        sys.exit(1)


def imagens_embutidas(caminho_pdf, numeros):
    """Imagens embutidas no próprio PDF, por página: {página: [{img, prop, usada}]}.
    Servem para (a) trocar o recorte do Docling pela ilustração original, limpa
    (sem pontas de texto nem fundo de página) e (b) recuperar ilustrações que o
    Docling nem detectou. Descarta fundos de página, imagens minúsculas, faixas
    decorativas e imagens repetidas em 3+ páginas (tarjas, molduras)."""
    import hashlib

    reader = PdfReader(str(caminho_pdf))
    brutas, paginas_por_hash = {}, {}
    for p in numeros:
        try:
            pagina = reader.pages[p - 1]
            prop_pagina = float(pagina.mediabox.width) / float(pagina.mediabox.height)
            # posição de cada imagem na página (comandos "Do" de imagens, na ordem de desenho)
            caixas = []

            def antes(op, args, cm, tm):
                if op == b"Do" and args and str(args[0]).startswith("/Im"):
                    xs = [cm[0] * u + cm[2] * v + cm[4] for u, v in ((0, 0), (1, 0), (0, 1), (1, 1))]
                    ys = [cm[1] * u + cm[3] * v + cm[5] for u, v in ((0, 0), (1, 0), (0, 1), (1, 1))]
                    caixas.append((min(xs), min(ys), max(xs), max(ys)))

            try:
                pagina.extract_text(visitor_operand_before=antes)
            except Exception:
                caixas = []
            imagens_pg = list(pagina.images)
            if len(caixas) != len(imagens_pg):
                caixas = [None] * len(imagens_pg)      # ordem não confere: sem posição
            lista = []
            for im, caixa in zip(imagens_pg, caixas):
                h = hashlib.md5(im.data).hexdigest()
                paginas_por_hash.setdefault(h, set()).add(p)
                lista.append((h, im, caixa))
            brutas[p] = (prop_pagina, lista)
        except Exception as erro:
            print(f"  Aviso: não consegui ler as imagens da página {p}: {erro}")

    area_pagina = {}
    for p in brutas:
        try:
            mb = reader.pages[p - 1].mediabox
            area_pagina[p] = float(mb.width) * float(mb.height)
        except Exception:
            area_pagina[p] = float("inf")
    trechos_pagina = {}
    for p in brutas:
        try:
            trechos_pagina[p] = _trechos_com_fonte(reader.pages[p - 1])
        except Exception:
            trechos_pagina[p] = []

    def coberta_depois(lista, k):
        """A imagem k fica >= 80% coberta por alguma imagem desenhada DEPOIS dela
        (camadas: couro de fundo < moldura < ilustração por cima)."""
        c = lista[k][2]
        if not c:
            return False
        area = max(1e-6, (c[2] - c[0]) * (c[3] - c[1]))
        for _, _, d in lista[k + 1:]:
            if not d:
                continue
            ix = max(0.0, min(c[2], d[2]) - max(c[0], d[0]))
            iy = max(0.0, min(c[3], d[3]) - max(c[1], d[1]))
            if ix * iy >= 0.8 * area:
                return True
        return False

    resultado, vistos = {}, set()
    for p, (prop_pagina, lista) in brutas.items():
        for k, (h, im, caixa) in enumerate(lista):
            if h in vistos or len(paginas_por_hash[h]) >= 3:
                continue
            if coberta_depois(lista, k):
                continue                                   # camada de fundo sob outra imagem
            fundo_sangrado = caixa and (caixa[2] - caixa[0]) * (caixa[3] - caixa[1]) >= area_pagina[p]
            try:
                img = im.image
            except Exception:
                continue
            w, hgt = img.size
            if min(w, hgt) < 120:
                continue
            prop = w / hgt
            if w > 1000 and abs(prop - prop_pagina) < 0.05 * prop_pagina:
                continue                                   # fundo de página inteira
            if (caixa and (caixa[2] - caixa[0]) * (caixa[3] - caixa[1]) >= 0.6 * area_pagina[p]
                    and _texto_no_miolo(trechos_pagina.get(p), caixa) >= 30):
                continue                                   # cobre a página e tem texto por cima: fundo
                                                           # (ilustração de página inteira não tem)
            if max(w, hgt) / min(w, hgt) > 4:
                continue                                   # faixa/tarja decorativa
            if _contraste(img) < 18:
                continue                                   # quase uniforme (fita, papel, mancha clara)
            if caixa and _texto_no_miolo(trechos_pagina.get(p), caixa) >= 100:
                continue                                   # fundo de quadro: tem texto por cima
            uniformidade = _uniformidade(img)
            if uniformidade >= 0.95:
                continue                                   # sombra/fita: quase tudo da mesma cor
            if fundo_sangrado and uniformidade >= 0.45:
                continue                                   # textura que ultrapassa a página (couro, moldura)
            vistos.add(h)
            resultado.setdefault(p, []).append({"img": img, "prop": prop, "usada": False, "caixa": caixa})
    return resultado


def _texto_no_miolo(trechos, caixa, margem=0.15):
    """Caracteres de texto do PDF na área central da caixa (sem as bordas, onde o
    texto pode só contornar uma ilustração). Muito texto = imagem de fundo."""
    if not trechos:
        return 0
    x0, y0, x1, y1 = caixa
    dx, dy = (x1 - x0) * margem, (y1 - y0) * margem
    return sum(n for x, y, _, n in trechos if x0 + dx <= x <= x1 - dx and y0 + dy <= y <= y1 - dy)


def _uniformidade(img):
    """Fração dos pixels visíveis com o mesmo tom de cinza (±14) da mediana.
    Sombras de quadro e fitas dão ~1.0; ilustrações reais ficaram entre 0.1 e 0.89."""
    im = img.convert("RGBA")
    im.thumbnail((64, 64))
    dados = im.tobytes()
    cinzas = sorted(int(0.299 * dados[k] + 0.587 * dados[k + 1] + 0.114 * dados[k + 2])
                    for k in range(0, len(dados), 4) if dados[k + 3] > 200)
    if len(cinzas) < 30:
        return 1.0
    mediana = cinzas[len(cinzas) // 2]
    return sum(1 for c in cinzas if abs(c - mediana) <= 14) / len(cinzas)


def _contraste(img):
    """Desvio-padrão do cinza (transparência sobre branco), numa miniatura."""
    from PIL import Image, ImageStat
    rgba = img.convert("RGBA")
    rgba.thumbnail((96, 96))
    fundo = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
    fundo.alpha_composite(rgba)
    return ImageStat.Stat(fundo.convert("L")).stddev[0]


def _para_png(img):
    """PNG não aceita CMYK/YCbCr: converte, preservando transparência quando houver."""
    if img.mode in ("RGB", "RGBA", "L", "LA", "P"):
        return img
    return img.convert("RGBA" if "A" in img.mode else "RGB")


def _assinatura(img):
    """Vetor 24x24 em cinza (transparência sobre branco), centrado na média."""
    from PIL import Image
    rgba = img.convert("RGBA")
    fundo = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
    fundo.alpha_composite(rgba)
    v = list(fundo.convert("L").resize((24, 24)).tobytes())
    media = sum(v) / len(v)
    return [x - media for x in v]


def _semelhanca(a, b):
    va, vb = _assinatura(a), _assinatura(b)
    num = sum(x * y for x, y in zip(va, vb))
    den = (sum(x * x for x in va) * sum(y * y for y in vb)) ** 0.5 or 1
    return num / den


SEMELHANCA_MINIMA = 0.45   # soldado recorte x original = 0.64; cabeçalho x peça dele = -0.23


def casar_embutida(embutidas, pagina, recorte):
    """Imagem embutida ainda não usada, na mesma página, com proporção parecida
    E visualmente semelhante ao recorte do Docling (evita trocar um cabeçalho
    montado com várias peças por uma das peças)."""
    prop = recorte.width / recorte.height
    melhor, nota = None, SEMELHANCA_MINIMA
    for e in embutidas.get(pagina, []):
        if e["usada"] or abs(e["prop"] - prop) >= 0.12 * prop:
            continue
        try:
            sim = _semelhanca(recorte, e["img"])
        except Exception:
            continue
        if sim >= nota:
            melhor, nota = e, sim
    if melhor:
        melhor["usada"] = True
        return melhor["img"]
    return None


# ---------------------------------------------------------------------------
# Quadros flutuantes (barras laterais)
# ---------------------------------------------------------------------------
# Abordagem conservadora: o texto só é marcado como quadro quando
#   (a) está INTEIRO dentro de uma imagem de fundo (nem minúscula, nem da página toda), e
#   (b) o grupo tem texto suficiente (exclui faixas/cabeçalhos de capítulo), e
#   (c) o grupo tem um título próprio: em família de fonte diferente da do corpo
#       (fontes decorativas de quadro) ou marcado como título pelo Docling;
# ou quando o título do quadro aparece entre colchetes nos marcadores do PDF.
# (O corpo dos quadros costuma usar a MESMA fonte do texto principal; só o título difere.)
# O texto NÃO é movido de lugar: só envolvido num callout do Obsidian.

MARCA_QUADRO = "⟦Q{}⟧"                     # ⟦Q7⟧ - removido na saída
RE_MARCA_QUADRO = re.compile("⟦Q(\\d+)⟧")
MIN_CARACTERES_QUADRO = 150      # faixas de título (pouco texto sobre imagem) não contam
QUADROS_RELATORIO = []


def _familia(fonte):
    """'/NDRPMY+BookAntiqua-Bold' -> 'bookantiqua'."""
    f = re.sub(r"^/?[A-Z]{6}\+", "", str(fonte).lstrip("/"))
    return re.split(r"[-,]", f)[0].lower()


def _caixas_de_fundo(pagina):
    """Caixas (x0, y0, x1, y1) das imagens desenhadas na página que podem ser
    fundo de quadro: nem minúsculas, nem do tamanho da página inteira."""
    pw, ph = float(pagina.mediabox.width), float(pagina.mediabox.height)
    caixas = []

    def antes(op, args, cm, tm):
        if op == b"Do" and args and str(args[0]).startswith("/Im"):
            xs = [cm[0] * u + cm[2] * v + cm[4] for u, v in ((0, 0), (1, 0), (0, 1), (1, 1))]
            ys = [cm[1] * u + cm[3] * v + cm[5] for u, v in ((0, 0), (1, 0), (0, 1), (1, 1))]
            x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
            w, h = x1 - x0, y1 - y0
            if w >= 60 and h >= 60 and w * h < 0.6 * pw * ph:
                caixas.append((x0, y0, x1, y1))

    try:
        pagina.extract_text(visitor_operand_before=antes)
    except Exception:
        pass
    return caixas


def _trechos_com_fonte(pagina):
    """[(x, y, fonte, n_caracteres)] do texto da página, em coordenadas da página."""
    trechos = []

    def visitor(texto, cm, tm, font_dict, font_size):
        t = (texto or "").strip()
        if not t:
            return
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        fonte = str((font_dict or {}).get("/BaseFont", "?"))
        trechos.append((x, y, fonte, len(t)))

    try:
        pagina.extract_text(visitor_text=visitor)
    except Exception:
        pass
    return trechos


def _dentro(x, y, caixa, folga=2):
    return caixa[0] - folga <= x <= caixa[2] + folga and caixa[1] - folga <= y <= caixa[3] + folga


def marcar_quadros(doc, caminho_pdf):
    """Marca, no documento do Docling, os itens de texto que pertencem a quadros.
    Retorna o número de quadros marcados."""
    from collections import Counter

    reader = PdfReader(str(caminho_pdf))
    laterais = {compacto(m["titulo"]) for m in ler_marcadores(reader) if m["lateral"]}
    numeros = sorted(doc.pages.keys())

    caixas, trechos, total_fontes = {}, {}, Counter()
    for p in numeros:
        try:
            pagina = reader.pages[p - 1]
        except IndexError:
            continue
        caixas[p] = _caixas_de_fundo(pagina)
        trechos[p] = _trechos_com_fonte(pagina)
        for _, _, fonte, n in trechos[p]:
            total_fontes[fonte] += n
    if not total_fontes:
        return 0
    familia_corpo = _familia(total_fontes.most_common(1)[0][0])

    # agrupa os itens de texto por (página, MAIOR caixa de fundo que contém o item inteiro;
    # quadros costumam ser várias imagens sobrepostas: sombra, papel, fita...)
    grupos = {}
    ordem = {}        # posição de cada item de texto na ordem de leitura
    for item, _ in doc.iterate_items():
        if not getattr(item, "text", None) or not getattr(item, "prov", None):
            continue
        rotulo = str(getattr(item, "label", ""))
        if "table" in rotulo or "picture" in rotulo or "page_" in rotulo:
            continue
        prov = item.prov[0]
        p = prov.page_no
        ordem[id(item)] = (len(ordem), p)
        if not caixas.get(p):
            continue
        try:
            bb = prov.bbox.to_bottom_left_origin(page_height=doc.pages[p].size.height)
        except Exception:
            continue
        contem = [(k, c) for k, c in enumerate(caixas[p])
                  if _dentro(bb.l, bb.b, c, 4) and _dentro(bb.r, bb.t, c, 4)]
        if not contem:
            continue
        indice = max(contem, key=lambda kc: (kc[1][2] - kc[1][0]) * (kc[1][3] - kc[1][1]))[0]
        fontes = Counter()
        for x, y, fonte, n in trechos.get(p, []):
            if bb.l - 2 <= x <= bb.r + 2 and bb.b - 4 <= y <= bb.t + 4:
                fontes[fonte] += n
        grupos.setdefault((p, indice), []).append((item, fontes, rotulo))

    n_quadros = 0
    for (p, _), itens in sorted(grupos.items(), key=lambda kv: kv[0]):
        itens.sort(key=lambda t: ordem[id(t[0])][0])
        total = sum(max(len(i.text), sum(f.values())) for i, f, _ in itens)
        # o TÍTULO do quadro tem de ser o primeiro item do grupo
        primeiro, fontes_1, rotulo_1 = itens[0]
        titulo_fonte = len(primeiro.text) < 80 and any(
            _familia(fonte) != familia_corpo and n >= 3 for fonte, n in fontes_1.items())
        titulo_docling = len(primeiro.text) < 80 and ("section_header" in rotulo_1 or rotulo_1.endswith("title"))
        # os itens têm de ser contínuos na leitura (sem texto principal intercalado):
        # ilustração grande ao fundo da página pega texto principal espalhado
        posicoes = [ordem[id(i)][0] for i, _, _ in itens]
        continuo = posicoes[-1] - posicoes[0] + 1 == len(posicoes)
        por_marcador = any(compacto(i.text) in laterais for i, _, _ in itens if len(i.text) < 80)
        por_fundo = total >= MIN_CARACTERES_QUADRO and continuo and (titulo_fonte or titulo_docling)
        if not (por_marcador or por_fundo):
            continue
        n_quadros += 1
        textos = " ".join(i.text for i, _, _ in itens)
        for item, _, _ in itens:
            item.text = item.text + MARCA_QUADRO.format(n_quadros)   # no fim: não atrapalha títulos/tabelas
        if por_marcador:
            motivo = "marcador [..] do PDF"
        else:
            motivo = "fundo + título em fonte própria" if titulo_fonte else "fundo + título do Docling"
        QUADROS_RELATORIO.append(f"[REVISAR] Pág. PDF {p}: quadro detectado ({motivo}): "
                                 f"'{RE_MARCA_QUADRO.sub('', textos)[:70]}…'")
    return n_quadros


def aplicar_callouts(md):
    """Envolve em callouts os blocos marcados com ⟦Qn⟧ (consecutivos, mesmo n).
    Se o primeiro bloco do quadro for um título, ele vira o título do callout."""
    blocos = re.split(r"\n{2,}", md)
    saida, atual, conteudo = [], None, []

    def fechar():
        if atual is None:
            return
        # título partido em duas linhas: "O EFEITO" (texto em maiúsculas) + "## MORGANA"
        # (ou "## O EFEITO" + "## MORGANA")
        m2 = RE_TITULO.match(conteudo[1]) if len(conteudo) > 2 else None
        m1 = RE_TITULO.match(conteudo[0])
        parte1 = m1.group(2) if m1 else conteudo[0].strip()
        if (m2 and len(parte1) <= 40 and "\n" not in parte1 and parte1.isupper()
                and m2.group(2).isupper() and len(m2.group(2)) <= 40):
            conteudo[:2] = [f"{m2.group(1)} {parte1} {m2.group(2)}"]
        m = RE_TITULO.match(conteudo[0])
        if m and len(conteudo) > 1:
            titulo, corpo = m.group(2), conteudo[1:]
        else:
            titulo, corpo = "", conteudo
        linhas = [f"> [!note] {titulo}".rstrip()]
        for k, bloco in enumerate(corpo):
            if k:
                linhas.append(">")
            linhas += ["> " + l if l.strip() else ">" for l in bloco.split("\n")]
        saida.append("\n".join(linhas))

    for bloco in blocos:
        m = RE_MARCA_QUADRO.search(bloco)
        n = int(m.group(1)) if m else None
        limpo = RE_MARCA_QUADRO.sub("", bloco)
        if n is not None and n == atual:
            conteudo.append(limpo)
            continue
        fechar()
        if n is None:
            atual, conteudo = None, []
            saida.append(bloco)
        else:
            atual, conteudo = n, [limpo]
    fechar()
    return "\n\n".join(saida)


def converter_pdf(caminho_pdf, pasta_saida, offset, intervalo=None, sufixo=""):
    from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import (
        PdfPipelineOptions, PictureDescriptionApiOptions, TableFormerMode)
    from docling.document_converter import DocumentConverter, PdfFormatOption
    from docling_core.types.doc import ImageRef, ImageRefMode

    # uma pasta por arquivo de saída: conversões de trechos diferentes (--paginas)
    # não sobrescrevem as imagens umas das outras
    pasta_imagens = pasta_saida / f"{caminho_pdf.stem}{sufixo}_files"

    opcoes = PdfPipelineOptions()
    opcoes.do_ocr = False
    opcoes.do_table_structure = True
    opcoes.table_structure_options.mode = TableFormerMode.ACCURATE  # tabelas sem bordas
    opcoes.table_structure_options.do_cell_matching = True
    # só no modo "modelo" o Docling manda todas as figuras ao modelo; nos outros a
    # triagem é feita por ler_imagem (OCR primeiro)
    opcoes.do_picture_description = LEITURA_IMAGENS == "modelo"
    opcoes.generate_picture_images = True
    opcoes.generate_page_images = True
    opcoes.images_scale = 2.0
    opcoes.enable_remote_services = True
    opcoes.accelerator_options = AcceleratorOptions(num_threads=8, device=AcceleratorDevice.CPU)
    opcoes.picture_description_options = PictureDescriptionApiOptions(
        url=f"{OLLAMA}/v1/chat/completions",
        params=dict(model=MODELO, max_tokens=2500),
        prompt=PROMPT_TRIAGEM,
        timeout=120,
        # padrão do Docling é 0.05: imagens com menos de 5% da página nem eram
        # enviadas ao modelo e acabavam descartadas (só sobrava "<!-- image -->")
        picture_area_threshold=MIN_AREA_PAGINA,
    )

    conversor = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opcoes)})
    print(f"Iniciando conversão de: {caminho_pdf.name} (offset de páginas: {offset})...")
    if intervalo:
        doc = conversor.convert(caminho_pdf, page_range=intervalo).document
    else:
        doc = conversor.convert(caminho_pdf).document

    numeros = sorted(doc.pages.keys())
    embutidas = imagens_embutidas(caminho_pdf, numeros)
    contador, transcricoes, estat = tratar_ilustracoes(doc, pasta_imagens, ImageRef, embutidas, caminho_pdf)
    n_quadros = marcar_quadros(doc, caminho_pdf)
    if n_quadros:
        print(f"Quadros flutuantes detectados: {n_quadros} (marcados como callout; veja o relatório)")
    print("Ilustrações: " + ", ".join(f"{k}: {v}" for k, v in estat.items()))

    # Exporta o documento INTEIRO (não quebra tabelas/parágrafos entre páginas).
    # As descrições do Docling não vão para a saída: as transcrições entram
    # no lugar exato de cada imagem, pelas referências provisórias.
    md = doc.export_to_markdown(image_mode=ImageRefMode.REFERENCED,
                                page_break_placeholder=QUEBRA_PAGINA,
                                include_annotations=False)
    for chave, texto in transcricoes.items():
        md = re.sub(r"!\[[^\]]*\]\(" + re.escape(chave) + r"\)", lambda _m, t=texto: t, md)
    md = re.sub(r"\n*<!-- image -->\n*", "\n\n", md)   # ornamentos ignorados: sem marcador vazio
    blocos = md.split(QUEBRA_PAGINA)
    numeros = sorted(doc.pages.keys())
    com_conteudo = sorted({prov.page_no for item, _ in doc.iterate_items() for prov in (item.prov or [])})
    if len(blocos) == len(com_conteudo):
        # páginas sem nenhum item (ex.: arte de página inteira não reconhecida) ficam com bloco vazio,
        # e entram no resgate pelo modelo de visão mais abaixo
        mapa = dict(zip(com_conteudo, blocos))
        blocos = [mapa.get(n, "") for n in numeros]
    elif len(blocos) != len(numeros):
        print(f"Aviso: {len(blocos)} blocos para {len(numeros)} páginas; numeração pode ficar deslocada.")

    # Imagens que o Docling não detectou (lidas direto do PDF)
    # caixas (origem embaixo à esquerda) das figuras que o Docling capturou e mantivemos
    capturadas = {}
    for picture in doc.pictures:
        if picture.image is None:
            continue
        try:
            prov = picture.prov[0]
            bb = prov.bbox.to_bottom_left_origin(page_height=doc.pages[prov.page_no].size.height)
            capturadas.setdefault(prov.page_no, []).append((bb.l, bb.b, bb.r, bb.t))
        except Exception:
            pass

    def dentro_de_capturada(p, caixa):
        if not caixa:
            return False
        cx, cy = (caixa[0] + caixa[2]) / 2, (caixa[1] + caixa[3]) / 2
        return any(l - 2 <= cx <= r + 2 and b - 2 <= cy <= t + 2 for l, b, r, t in capturadas.get(p, []))

    extras = {p: [e["img"] for e in lista if not e["usada"] and not dentro_de_capturada(p, e["caixa"])]
              for p, lista in embutidas.items()}
    extras = {p: v for p, v in extras.items() if v}
    n_extras = sum(len(v) for v in extras.values())
    if n_extras:
        print(f"Imagens não detectadas pelo Docling, recuperadas do PDF: {n_extras}")

    partes = []
    for num_pagina, bloco in zip(numeros, blocos):
        pagina_livro = num_pagina - offset
        bloco = bloco.strip()
        for img in extras.get(num_pagina, []):
            try:
                resposta = ler_imagem(img.convert("RGB"), estat, num_pagina)
            except Exception:
                resposta = ""
            if eh_transcricao_valida(resposta):
                bloco += f"\n\n{resposta}"
            else:
                contador += 1
                pasta_imagens.mkdir(parents=True, exist_ok=True)
                nome = f"ilustracao_{contador:03d}.png"
                _para_png(img).save(pasta_imagens / nome, format="PNG")
                uri = urllib.parse.quote(f"{pasta_imagens.name}/{nome}")
                bloco += f"\n\n![Ilustração recuperada do PDF]({uri})"
        limpo = bloco.replace("<!-- image -->", "").strip()
        page = doc.pages[num_pagina]
        # Página praticamente vazia: resgata pelo modelo de visão (como no original)
        if len(limpo) < 40 and "![" not in bloco and page.image and page.image.pil_image:
            print(f"Resgatando página {num_pagina} (livro p. {pagina_livro})...")
            resposta = ler_imagem(page.image.pil_image, estat, num_pagina)
            prefixo = f"{limpo}\n\n" if limpo else ""
            if resposta.strip().upper() == "DESENHO":
                contador += 1
                pasta_imagens.mkdir(parents=True, exist_ok=True)
                nome = f"pagina_{num_pagina:03d}.png"
                page.image.pil_image.save(pasta_imagens / nome, format="PNG")
                bloco = f"{prefixo}![Página {pagina_livro}]({pasta_imagens.name}/{nome})"
            else:
                bloco = f"{prefixo}{resposta}"
        if pagina_livro > 0:
            partes.append(MARCADOR_PAGINA.format(pagina_livro))
        if bloco:
            partes.append(bloco)
    return "\n\n".join(partes), contador, pasta_imagens   # callouts: depois do pós-processamento


# ---------------------------------------------------------------------------
# Offset automático (--offset=auto)
# ---------------------------------------------------------------------------

def _amostra_de_paginas(n, quantidade=37):
    """Páginas espalhadas pelo PDF (5% a 95%), sem as primeiras (capa, créditos)."""
    return sorted({max(1, min(n, round(n * f / 40))) for f in range(2, 2 + quantidade)} - {0})


def estimar_offset(reader, paginas=None):
    """Offset = página do PDF - número impresso. Em cada página da amostra, as
    linhas que são só um número de 1 a 3 dígitos votam em (página - número).
    Retorna dict {offset, votos, amostras, divergentes: [(pág, offsets)]} ou None."""
    from collections import Counter
    n = len(reader.pages)
    paginas = paginas or _amostra_de_paginas(n)
    votos, por_pagina = Counter(), []
    for p in paginas:
        try:
            texto = reader.pages[p - 1].extract_text() or ""
        except Exception:
            continue
        numeros = {int(l) for l in (x.strip() for x in texto.splitlines()) if re.fullmatch(r"\d{1,3}", l)}
        candidatos = {p - x for x in numeros if 0 <= p - x < 60}
        votos.update(candidatos)
        por_pagina.append((p, candidatos))
    if not votos:
        return None
    offset, n_votos = votos.most_common(1)[0]
    com_numero = [(p, c) for p, c in por_pagina if c]
    # divergente: a página tem número, mas nenhum bate com o offset escolhido
    divergentes = [(p, sorted(c)) for p, c in com_numero if offset not in c]
    return {"offset": offset, "votos": n_votos, "amostras": len(com_numero), "divergentes": divergentes}


# ---------------------------------------------------------------------------
# Marcas d'água e cabeçalhos/rodapés corridos
# ---------------------------------------------------------------------------

MARCA_DAGUA_MIN = 0.80     # texto em 80%+ das páginas = marca d'água: sai de qualquer lugar da linha
CABECALHO_MIN = 0.35       # linha em 35%+ das páginas = cabeçalho corrido: sai só se for a linha inteira
# medido: cabeçalhos corridos 43-58% das páginas; marca d'água do Tormenta 20 100%;
# perfis de criatura ("Atributos: Agilidade d6...") até 22%; "Habilidades Especiais:" 22%


def _chave_repetida(linha):
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", linha.strip().lower()))


def _pode_ser_repetida(chave):
    """Só textos que não são conteúdo comum de regras: nada de números puros,
    dados (d6), rótulos ('Habilidades Especiais:') ou perfis ('Aparar: 5')."""
    if len(chave) < 4 or not re.search(r"[a-zà-ú]", chave):
        return False
    if re.search(r"\bd#|:\s*#|:$", chave):
        return False
    return True


def detectar_repetidos(reader):
    """Textos curtos que se repetem em muitas páginas do PDF (amostra).
    Retorna [(texto_original, chave, fração, tipo)] com tipo 'marca' ou 'cabecalho'."""
    from collections import Counter
    n = len(reader.pages)
    if n < 10:
        return []
    amostra = _amostra_de_paginas(n, 60) if n > 60 else list(range(1, n + 1))
    contagem, original, alturas = Counter(), {}, {}
    for p in amostra:
        chaves = {}
        for l, y in _linhas_com_posicao(reader.pages[p - 1]):
            if 4 <= len(l) <= 80:
                c = _chave_repetida(l)
                chaves.setdefault(c, round(y / ALTURA_CABECALHO))
                original.setdefault(c, l)
        contagem.update(chaves.keys())
        for c, faixa in chaves.items():
            alturas.setdefault(c, Counter())[faixa] += 1
    achados = []
    for chave, k in contagem.most_common():
        fracao = k / len(amostra)
        if fracao < CABECALHO_MIN:
            break
        if not _pode_ser_repetida(chave):
            continue
        if fracao >= MARCA_DAGUA_MIN:
            achados.append((original[chave], chave, fracao, "marca"))
        elif alturas[chave].most_common(1)[0][1] >= 0.8 * k:
            # cabeçalho corrido fica sempre na mesma altura (topo, rodapé ou girado na
            # lateral); repetido em alturas variadas é conteúdo (ex.: rótulo "REFERÊNCIA"
            # das notas laterais do Numenera, 51% das páginas)
            achados.append((original[chave], chave, fracao, "cabecalho"))
    return achados


ALTURA_CABECALHO = 0.02   # tolerância de altura (fração da página) para "mesmo lugar em toda página"


def _linhas_com_posicao(pagina):
    """[(texto, y relativo 0=base..1=topo)]: trechos do pypdf agrupados pela
    linha de base. Sem posição legível, cai para extract_text (y=None)."""
    trechos = []

    def visitor(texto, cm, tm, font_dict, font_size):
        if (texto or "").strip():
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            trechos.append((texto, y))

    try:
        pagina.extract_text(visitor_text=visitor)
        altura = float(pagina.mediabox.height) or 1
    except Exception:
        return []
    linhas = {}
    for texto, y in trechos:
        for parte in texto.split("\n"):
            linhas.setdefault(round(y), []).append(parte)
    saida = []
    for y, partes in linhas.items():
        t = re.sub(r"\s+", " ", "".join(partes)).strip()
        if t:
            saida.append((t, y / altura))
    return saida


def _mascarar(texto):
    """Para o relatório: e-mails viram <e-mail> (marcas d'água trazem dados do comprador)."""
    return re.sub(r"[\w.%+-]+@[\w.-]+", "<e-mail>", texto)


def remover_repetidos(paginas, repetidos, rel):
    """Remove marcas d'água (de qualquer ponto da linha) e cabeçalhos corridos
    (só a linha inteira, nunca títulos). Registra no relatório quantas vezes."""
    if not repetidos:
        return
    marcas = [r for r in repetidos if r[3] == "marca"]
    cabecalhos = {r[1]: r for r in repetidos if r[3] == "cabecalho"}
    # marca d'água: casa com espaços flexíveis e sem diferenciar maiúsculas
    padroes = [(r, re.compile(r"\s*".join(re.escape(c) for c in r[0].replace(" ", "")), re.I)) for r in marcas]
    removidas, titulos = {}, {}
    for pagina_pdf, linhas in paginas:
        novas = []
        for k, linha in enumerate(linhas):
            seguinte = next((l.strip() for l in linhas[k + 1:] if l.strip()), "")
            atual = linha
            for r, padrao in padroes:
                if padrao.search(atual):
                    atual = padrao.sub(" ", atual)
                    removidas[r[0]] = removidas.get(r[0], 0) + 1
            if atual is not linha:
                atual = re.sub(r"(?<=\S) {2,}", " ", atual).rstrip()
                if re.fullmatch(r"\s*(#+|[-*>]|\|?[\s|]*)\s*", atual):
                    continue                  # sobrou só a marcação (ex.: "## ")
                atual = re.sub(r"^(#+|[-*]|>)\s{2,}", r"\1 ", atual)
            chave = _chave_repetida(re.sub(r"^\*\*(.*)\*\*$", r"\1", atual.strip()))
            if chave in cabecalhos:
                # título, ou linha logo antes de um título (abertura de capítulo: "CAPÍTULO 3" + "# Magia")
                if RE_TITULO.match(atual.strip()) or RE_TITULO.match(seguinte):
                    titulos.setdefault(cabecalhos[chave][0], []).append(pagina_pdf)
                else:
                    removidas[cabecalhos[chave][0]] = removidas.get(cabecalhos[chave][0], 0) + 1
                    continue
            novas.append(atual)
        linhas[:] = novas
    for texto, n in removidas.items():
        r = next(x for x in repetidos if x[0] == texto)
        if r[3] == "marca":   # costuma trazer nome/e-mail do comprador: não repete o texto
            mostra = f"oculto, {len(texto)} caracteres"
            rel.append(f"[REVISAR] marca d'água removida {n}x (em {r[2]:.0%} das páginas do PDF): '{mostra}'")
        else:
            rel.append(f"[REVISAR] cabeçalho/rodapé corrido removido {n}x (em {r[2]:.0%} das páginas do PDF): "
                       f"'{_mascarar(texto)[:70]}'")
    for texto, pags in titulos.items():
        rel.append(f"[REVISAR] título igual a um cabeçalho corrido mantido (págs. PDF "
                   f"{', '.join(map(str, pags[:8]))}): '{_mascarar(texto)[:70]}'")


# ---------------------------------------------------------------------------
# Deslocamento de quadros flutuantes (consulta ao modelo)
# ---------------------------------------------------------------------------

PROMPT_CONTINUIDADE = (
    "Num livro, um quadro lateral interrompeu o texto principal. Abaixo estão o FIM de um "
    "parágrafo e o INÍCIO do texto que vem depois do quadro.\n\n"
    "FIM: «{a}»\n\nINÍCIO: «{b}»\n\n"
    "O INÍCIO é a continuação direta da mesma frase do FIM (a frase foi partida ao meio)? "
    "Responda apenas SIM ou NAO."
)
MAX_CONSULTAS_QUADROS = 40   # limite de consultas ao modelo por conversão (Ollama com paralelismo 1)


def _eh_texto_corrido(bloco):
    b = bloco.strip()
    return bool(b) and not (b.startswith(("#", ">", "|", "!", "<!--", "`📄", "- ", "* ")) or RE_MARCADOR.match(b))


def candidatos_a_mover(blocos):
    """Índices (i_a, i_callouts, i_b): parágrafo A sem pontuação final, um ou mais
    callouts (e marcadores de página) e um parágrafo B que começa com minúscula."""
    achados = []
    for i, bloco in enumerate(blocos):
        if not bloco.startswith("> [!note]") or i == 0 or blocos[i - 1].startswith("> [!note]"):
            continue
        a = blocos[i - 1]
        j = i
        while j < len(blocos) and (blocos[j].startswith("> [!note]") or RE_MARCADOR.match(blocos[j].strip())):
            j += 1
        if j >= len(blocos):
            continue
        b = blocos[j]
        if not (_eh_texto_corrido(a) and _eh_texto_corrido(b)):
            continue
        if re.search(r"[.!?:;…\"”»)\]*]\s*$", a.strip()):
            continue
        if not re.match(r"^[a-zà-ÿ(,]", b.strip()):
            continue
        achados.append((i - 1, list(range(i, j)), j))
    return achados


def mover_quadros(md, rel, consultar=None):
    """Quando um quadro partiu uma frase do texto principal (A sem ponto final,
    B começando com minúscula), pergunta ao modelo se A+B é uma frase contínua.
    SIM: une A+B e põe o(s) quadro(s) logo depois. NAO ou dúvida: não mexe."""
    consultar = consultar or consultar_ollama_texto
    blocos = re.split(r"\n{2,}", md)
    candidatos = candidatos_a_mover(blocos)
    if not candidatos:
        return md
    unir, consultas = {}, 0
    for ia, meio, ib in candidatos:
        if consultas >= MAX_CONSULTAS_QUADROS:
            rel.append(f"Limite de {MAX_CONSULTAS_QUADROS} consultas para mover quadros atingido; restantes não avaliados.")
            break
        a, b = blocos[ia].strip(), blocos[ib].strip()
        consultas += 1
        try:
            resposta = consultar(PROMPT_CONTINUIDADE.format(a=a[-300:], b=b[:300]))
        except Exception as erro:
            rel.append(f"Quadro não movido (Ollama falhou: {erro}): '{b[:50]}…'")
            continue
        r = unicodedata.normalize("NFKD", resposta).encode("ascii", "ignore").decode().strip().upper()
        if re.match(r"^SIM\b", r):
            unir[ia] = (meio, ib)
            rel.append(f"[REVISAR] quadro movido para depois da frase que ele partia: "
                       f"'…{a[-40:]}' + '{b[:40]}…'")
        else:
            rel.append(f"Quadro mantido (modelo respondeu '{resposta[:20]}'): '…{a[-40:]}' / '{b[:40]}…'")
    if not unir:
        return md
    saida, pular = [], set()
    for i, bloco in enumerate(blocos):
        if i in pular:
            continue
        if i in unir:
            meio, ib = unir[i]
            a, b = bloco.rstrip(), blocos[ib].strip()
            junto = a[:-1] + b if re.search(r"[a-zà-ÿ]-$", a) else f"{a} {b}"
            saida.append(junto)
            saida += [blocos[k] for k in meio]
            pular.update(meio)
            pular.add(ib)
            continue
        saida.append(bloco)
    return "\n\n".join(saida)


# ---------------------------------------------------------------------------
# Modo perfil (--perfil): levantamento rápido do PDF, só com pypdf
# ---------------------------------------------------------------------------

def perfil(caminho_pdf):
    """Resumo do PDF para decidir os parâmetros da conversão. Retorna o texto."""
    from collections import Counter
    reader = PdfReader(str(caminho_pdf))
    n = len(reader.pages)
    out = [f"Perfil de: {caminho_pdf.name}",
           f"Páginas: {n}   Tamanho: {caminho_pdf.stat().st_size / 1e6:.1f} MB", ""]

    # Marcadores
    marcadores = ler_marcadores(reader)
    if marcadores:
        niveis = Counter(m["nivel"] for m in marcadores)
        laterais = sum(m["lateral"] for m in marcadores)
        out.append(f"Marcadores: {len(marcadores)} (por nível: "
                   + ", ".join(f"{'#' * k}={v}" for k, v in sorted(niveis.items()))
                   + f"); entre colchetes (quadros): {laterais}")
        out.append("  Amostra da árvore:")
        vistos = Counter()
        for m in marcadores:
            if vistos[m["nivel"]] < (6 if m["nivel"] <= 2 else 3):
                vistos[m["nivel"]] += 1
                out.append(f"    {'  ' * (m['nivel'] - 1)}{'#' * m['nivel']} {m['titulo'][:60]}  (PDF {m['pagina_pdf']})")
    else:
        out.append("Marcadores: nenhum (níveis de título virão do tamanho da fonte)")
    out.append("")

    # Offset
    est = estimar_offset(reader)
    if est:
        estavel = "estável" if not est["divergentes"] else f"{len(est['divergentes'])} página(s) divergente(s)"
        out.append(f"Offset estimado: {est['offset']} ({est['votos']} de {est['amostras']} páginas com número; {estavel})")
        for p, c in est["divergentes"][:8]:
            out.append(f"    PDF {p}: números indicam offset {c}")
    else:
        out.append("Offset estimado: não encontrado (sem números de página no texto); informe à mão")
        est = {"offset": 0}
    out.append("")

    # Fontes (amostra): corpo = tamanho/família com mais caracteres
    por_tamanho, por_familia, maiores = Counter(), Counter(), Counter()
    amostra = _amostra_de_paginas(n, 30)
    for p in amostra:
        trechos = []

        def visitor(texto, cm, tm, font_dict, font_size):
            t = (texto or "").strip()
            if not t or not font_size:
                return
            escala = (tm[2] ** 2 + tm[3] ** 2) ** 0.5 * ((cm[2] ** 2 + cm[3] ** 2) ** 0.5 or 1)
            fam = _familia((font_dict or {}).get("/BaseFont", "?"))
            trechos.append((t, round(font_size * (escala or 1), 1), fam))

        try:
            reader.pages[p - 1].extract_text(visitor_text=visitor)
        except Exception:
            continue
        for t, tam, fam in trechos:
            por_tamanho[tam] += len(t)
            por_familia[fam] += len(t)
            if len(t) <= 60:
                maiores[(tam, fam)] += 1
    if por_tamanho:
        corpo = por_tamanho.most_common(1)[0][0]
        out.append(f"Fonte do corpo: {corpo} pt, família '{por_familia.most_common(1)[0][0]}'")
        out.append("Famílias (por caracteres): " + ", ".join(f"{f} {k}" for f, k in por_familia.most_common(6)))
        cand = sorted(((tam, fam, k) for (tam, fam), k in maiores.items() if tam > corpo * 1.15 and k >= 3),
                      reverse=True)[:8]
        if cand:
            out.append("Tamanhos maiores que o corpo (candidatos a título; trechos curtos na amostra):")
            for tam, fam, k in cand:
                out.append(f"    {tam} pt  {fam}  ({k}x)")
    out.append("")

    # Imagens e páginas sem texto (amostra)
    sem_texto, com_fundo, n_imgs = [], [], 0
    for p in amostra:
        pagina = reader.pages[p - 1]
        try:
            texto = pagina.extract_text() or ""
        except Exception:
            texto = ""
        if len(texto.strip()) < 40:
            sem_texto.append(p)
        pw, ph = float(pagina.mediabox.width), float(pagina.mediabox.height)
        caixas = []

        def antes(op, args, cm, tm):
            if op == b"Do" and args and str(args[0]).startswith("/Im"):
                caixas.append(abs(cm[0] * cm[3] - cm[1] * cm[2]))

        try:
            pagina.extract_text(visitor_operand_before=antes)
        except Exception:
            pass
        n_imgs += len(caixas)
        if any(a >= 0.9 * pw * ph for a in caixas):
            com_fundo.append(p)
    out.append(f"Imagens (amostra de {len(amostra)} páginas): {n_imgs} desenhadas "
               f"(~{n_imgs / max(1, len(amostra)):.1f} por página); fundo de página inteira em "
               f"{len(com_fundo)}; páginas quase sem texto: {len(sem_texto)}"
               + (f" (PDF {', '.join(map(str, sem_texto[:10]))})" if sem_texto else ""))
    out.append("")

    # Repetições
    repetidos = detectar_repetidos(reader)
    if repetidos:
        out.append("Textos repetidos em muitas páginas (serão removidos na conversão):")
        for texto, _, fracao, tipo in repetidos[:10]:
            mostra = (f"oculto, {len(texto)} caracteres" if tipo == "marca"
                      else _mascarar(texto)[:60])
            out.append(f"    {fracao:.0%}  {'marca d’água' if tipo == 'marca' else 'cabeçalho corrido'}: '{mostra}'")
    else:
        out.append("Textos repetidos em muitas páginas: nenhum")
    out.append("")

    # Sugestão de comando e de trechos para teste
    opcoes = "" if marcadores else "  (sem marcadores: confira os níveis; ajuste --limiar-fonte se preciso)"
    out.append("Comando sugerido:")
    out.append(f'    python converter_v2.py "{caminho_pdf.name}" PASTA_SAIDA {est["offset"]}{opcoes}')
    sugestoes = []
    meio = n // 2
    for ini in (max(1, n // 10), max(1, meio - 3)):
        sugestoes.append(f"--paginas={ini}-{min(n, ini + 7)}")
    if marcadores and any(m["lateral"] for m in marcadores):
        p = next(m["pagina_pdf"] for m in marcadores if m["lateral"])
        sugestoes.append(f"--paginas={max(1, p - 1)}-{min(n, p + 2)}  (tem quadro)")
    out.append("Trechos para teste rápido: " + "; ".join(sugestoes))
    return "\n".join(out)


def carregar_config(caminho):
    """--config=arquivo.json: substitui limites do script, ex.
    {"MIN_CARACTERES_QUADRO": 200, "SEMELHANCA_MINIMA": 0.5}. Só aceita
    constantes existentes, numéricas, em MAIÚSCULAS."""
    dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    g = globals()
    for nome, valor in dados.items():
        if not (nome.isupper() and nome in g and isinstance(g[nome], (int, float))
                and not isinstance(g[nome], bool) and isinstance(valor, (int, float))):
            print(f"Erro: '{nome}' não é um limite configurável (veja CONVERTER_V2.md).")
            sys.exit(1)
        g[nome] = type(g[nome])(valor) if isinstance(g[nome], float) else int(valor)
        print(f"Config: {nome} = {g[nome]}")


# ---------------------------------------------------------------------------
# Linha de comando
# ---------------------------------------------------------------------------

def main():
    args = sys.argv[1:]
    global LIMIAR_FONTE, MODELO, LEITURA_IMAGENS
    for a in args:
        if a.startswith("--imagens="):
            LEITURA_IMAGENS = a.split("=", 1)[1].strip().lower()
            if LEITURA_IMAGENS not in ("auto", "ocr", "modelo"):
                print("Erro: --imagens deve ser auto, ocr ou modelo.")
                sys.exit(1)
    args = [a for a in args if not a.startswith("--imagens=")]
    sem_marcadores = "--sem-marcadores" in args
    for a in args:
        if a.startswith("--modelo="):
            MODELO = a.split("=", 1)[1]
    args = [a for a in args if not a.startswith("--modelo=")]
    for a in args:
        if a.startswith("--limiar-fonte="):
            LIMIAR_FONTE = float(a.split("=", 1)[1].rstrip("%")) / (100 if a.endswith("%") else 1)
    args = [a for a in args if a != "--sem-marcadores" and not a.startswith("--limiar-fonte=")]
    manter_repetidos = "--manter-repetidos" in args
    mover = "--sem-mover-quadros" not in args
    for a in args:
        if a.startswith("--config="):
            carregar_config(a.split("=", 1)[1])
    args = [a for a in args if a not in ("--manter-repetidos", "--sem-mover-quadros")
            and not a.startswith("--config=")]
    if not args:
        print(__doc__)
        sys.exit(1)

    if args[0] == "--perfil":
        if len(args) < 2 or not Path(args[1]).is_file():
            print('Uso: python converter_v2.py --perfil "livro.pdf" [--salvar]')
            sys.exit(1)
        caminho_pdf = Path(args[1]).resolve()
        texto = perfil(caminho_pdf)
        print(texto)
        if "--salvar" in args:
            destino = Path(args[args.index("--salvar") + 1]) if args.index("--salvar") + 1 < len(args) \
                else caminho_pdf.parent
            arquivo = (destino if destino.is_dir() else destino.parent) / f"{caminho_pdf.stem}.perfil.txt"
            arquivo.write_text(texto + "\n", encoding="utf-8")
            print(f"\nPerfil salvo em: {arquivo}")
        return

    def resolver_offset(valor, caminho_pdf):
        if valor != "auto":
            return int(valor)
        est = estimar_offset(PdfReader(str(caminho_pdf)))
        if not est:
            print("Erro: offset automático não encontrou números de página; informe o offset à mão.")
            sys.exit(1)
        print(f"Offset automático: {est['offset']} ({est['votos']} de {est['amostras']} páginas com número)")
        for p, c in est["divergentes"][:5]:
            print(f"Aviso: na página {p} do PDF os números indicam offset {c}; confira com --perfil.")
        return est["offset"]

    if args[0] == "--so-pos":
        if len(args) < 3:
            print('Uso: python converter_v2.py --so-pos "livro.md" "livro.pdf" [offset]')
            sys.exit(1)
        caminho_md, caminho_pdf = Path(args[1]).resolve(), Path(args[2]).resolve()
        offset = resolver_offset(args[3].replace("--offset=", ""), caminho_pdf) if len(args) > 3 else 0
        md = caminho_md.read_text(encoding="utf-8")
        arquivo_saida = caminho_md.with_name(caminho_md.stem + ".pos.md")
    else:
        caminho_pdf = Path(args[0]).resolve()
        if not caminho_pdf.is_file():
            print(f"Erro: O arquivo '{caminho_pdf}' não foi encontrado.")
            sys.exit(1)
        pasta_saida, offset, intervalo = caminho_pdf.parent, 0, None
        for arg in args[1:]:
            if arg.startswith("--paginas="):
                a, _, b = arg.split("=", 1)[1].partition("-")
                intervalo = (int(a), int(b or a))
            elif arg.lstrip("-").isdigit() or arg in ("auto", "--offset=auto") or arg.startswith("--offset="):
                offset = resolver_offset(arg.replace("--offset=", ""), caminho_pdf)
            else:
                pasta_saida = Path(arg).resolve()
                pasta_saida.mkdir(parents=True, exist_ok=True)
        if LEITURA_IMAGENS != "ocr":
            verificar_modelo()
        print(f"Leitura das imagens: {LEITURA_IMAGENS}")
        sufixo = f".p{intervalo[0]}-{intervalo[1]}" if intervalo else ""
        md, contador, pasta_imagens = converter_pdf(caminho_pdf, pasta_saida, offset, intervalo, sufixo)
        arquivo_saida = pasta_saida / f"{caminho_pdf.stem}{sufixo}.md"
        if contador:
            print(f"{contador} ilustrações salvas em: {pasta_imagens}")

    print("Pós-processando (títulos, tabelas, hifenização)...")
    md, relatorio = pos_processar(md, caminho_pdf, offset, sem_marcadores, manter_repetidos)
    md = aplicar_callouts(md)
    if mover and LEITURA_IMAGENS != "ocr" and args[0] != "--so-pos" and "> [!note]" in md:
        print("Verificando quadros que partem frases (consulta ao modelo)...")
        try:   # etapa opcional: um erro aqui não pode perder horas de conversão
            md = mover_quadros(md, relatorio)
        except Exception as erro:
            print(f"Aviso: deslocamento de quadros falhou ({erro}); quadros mantidos no lugar.")
    relatorio += QUADROS_RELATORIO + FAIXAS_RELATORIO
    relatorio = [RE_MARCA_QUADRO.sub("", r) for r in relatorio]
    arquivo_saida.write_text(md, encoding="utf-8")
    arquivo_rel = arquivo_saida.with_suffix(".relatorio.txt")
    arquivo_rel.write_text("\n".join(relatorio) + "\n", encoding="utf-8")

    revisar = sum(1 for r in relatorio if r.startswith("[REVISAR]"))
    print(f"Concluído! Markdown salvo em: {arquivo_saida}")
    print(f"Relatório: {arquivo_rel} ({len(relatorio)} alterações, {revisar} para revisar)")


if __name__ == "__main__":
    main()
