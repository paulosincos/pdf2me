# pdf2md — guia de manutenção

Converte livros de RPG em PDF para Markdown, lido no **Obsidian** (callouts
`> [!note]`, imagens em `<nome>_files/`, marcador `` `📄 Pág. X` ``). A
**fidelidade ao livro** importa mais que a aparência: nunca inventar texto,
valores ou títulos; na dúvida, não mexer e marcar `[REVISAR]` no relatório.

Este guia descreve **o que cada passo faz, por que cada regra existe, onde ela
está no código e como testar**. Pendências: [TODO.md](TODO.md).
Instruções para agentes: [AGENTS.md](AGENTS.md). Tradução EN→PT com glossário
oficial: §5.26 (glossário) e §5.27 (tradutor); o plano original está em
[TRANSLATION_PLAN.md](TRANSLATION_PLAN.md).

---

## 1. Instalação

```shell
py install 3.12
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install docling pypdf rapidocr onnxruntime
```

- **Python ≥ 3.10** (a venv do projeto é 3.12).
- **Docling**: conversão do PDF (layout, texto, tabelas, figuras). Testado com
  docling 2.150.1 / docling-core 2.107.0. Só o motor `docling` precisa dele;
  `post`, `profile` e os testes rápidos rodam só com pypdf e Pillow.
- **pypdf**: marcadores, texto com fonte e posição, imagens embutidas.
- **rapidocr + onnxruntime** (opcionais): OCR das figuras (§5.14–5.15). Sem
  eles, só o OCR fica desligado.
- **Ollama** local em `http://localhost:11434` com um modelo de visão (padrão
  `gemma:gen`), paralelismo 1: as imagens vão uma por vez (custa tempo, não dá
  erro). A conversão verifica no início se o modelo existe (exceto no modo
  `--images ocr`, que não usa o modelo).
- Opcional, para os testes: `coverage` (medição de cobertura, §7).
- Opcional: `pip install -e .` instala o comando `pdf2md` (ver `pyproject.toml`).
  Sem isso, use `python -m pdf2md` na raiz do projeto ou o `pdf2md.bat`.
- A venv foi criada quando o projeto ficava em `C:\dev\py312env`: os atalhos
  `.exe` dela (`pip.exe`...) apontam para o caminho antigo. Use sempre
  `.\venv\Scripts\python.exe -m pip ...`.

## 2. Uso

```shell
# conversão completa (saída ao lado do PDF, ou em -o PASTA)
.\venv\Scripts\python.exe -m pdf2md convert "livro.pdf" -o saida --offset 2

# trecho (páginas do PDF), offset descoberto sozinho, só OCR (sem modelo)
.\venv\Scripts\python.exe -m pdf2md convert "livro.pdf" -o saida --pages 30-45 --offset auto --images ocr

# só o pós-processamento de um Markdown já convertido (sem Docling nem Ollama)
.\venv\Scripts\python.exe -m pdf2md post "livro.md" --pdf "livro.pdf" --offset 2

# levantamento do PDF (segundos, só pypdf): marcadores, offset, fontes, imagens, repetições
.\venv\Scripts\python.exe -m pdf2md profile "livro.pdf" [--save [PASTA]]

# passos, parâmetros, motores e serviços; config final
.\venv\Scripts\python.exe -m pdf2md steps
.\venv\Scripts\python.exe -m pdf2md config --config configs\exemplo.json

# glossário EN->PT a partir de pares de livros já convertidos (§5.26)
.\venv\Scripts\python.exe -m pdf2md glossary glossary\pares.json [-o glossary\glossario.tsv]

# tradução EN->PT de um Markdown já convertido (§5.27)
.\venv\Scripts\python.exe -m pdf2md translate "livro.md" [--pages 10-20] [--side-by-side]
```

`pdf2md.bat ARGS` = `python -m pdf2md ARGS` com o Python da venv, de qualquer pasta.

| Opção | Efeito |
|---|---|
| `--offset N\|auto` | (página do PDF) − (página impressa). Pág. 1 do livro = pág. 3 do PDF → 2. `auto` estima pelo número impresso (§5.9). Padrão: `"offset"` da config, senão 0 |
| `--pages A-B` | só as páginas A a B do PDF; saída `<nome>.pA-B.md`, imagens em `<nome>.pA-B_files/` |
| `--config ARQ\|NOME` | config JSON (§4); padrão `configs/default.json` |
| `--set passo.param=VALOR` | parâmetro de um passo (VALOR lido como JSON) |
| `--enable P` / `--disable P` | liga/desliga um passo |
| `--engine-set PARAM=VALOR` | parâmetro do motor |
| `--service secao.chave=VALOR` | serviço (§4.3), ex. `ollama.model=qwen:gen` |
| `--images auto\|ocr\|model` | atalho de `--service images.mode=...` (§5.15) |
| `--model NOME` | atalho de `--service ollama.model=...` |
| `--report review\|all` | relatório só com os itens `[REVISAR]` (padrão) ou com todas as alterações. Padrão: `"report": {"level": ...}` da config, senão `review` |

Equivalência com as opções do protótipo `converter_v2.py`: `--sem-marcadores` =
`--disable read_bookmarks`; `--manter-repetidos` = `--disable
remove_repeated_lines --disable remove_side_tabs`; `--limiar-fonte=X` = `--set
measure_fonts.threshold=X`; `--sem-mover-quadros` = `--disable move_boxes`;
`--so-pos` = comando `post`; `--perfil` = comando `profile`; `--imagens=modelo`
= `--images model`.

Saídas:

- `<nome>.md` — o Markdown, com `` `📄 Pág. X` `` (página impressa) antes de cada página.
- `<nome>_files/` — ilustrações (`ilustracao_NNN.png`, `pagina_NNN.png`).
- `<nome>.relatorio.txt` — por padrão, só os itens `[REVISAR]` (decisões
  incertas que valem conferência no PDF), com uma 1ª linha `#` dizendo quantas
  alterações automáticas foram omitidas. Com `--report all`, tudo o que foi
  alterado.
- `<nome>.relatorio.jsonl` — as mesmas entradas, uma linha JSON por entrada,
  com o passo que a escreveu (`step`), para filtrar ou comparar versões.
- `<nome>.docling.json` — só com `--engine-set checkpoint_out=true` (§3.4).

Offset: rode `profile` antes (mostra o offset estimado e as páginas divergentes)
ou use `auto`.

## 3. Arquitetura

```
pdf2md/
  cli.py          comandos convert | post | profile | glossary | translate | steps | config
  pipeline.py     monta os passos a partir da config, valida, executa
  config.py       JSON com "extends" e overrides de linha de comando
  services.py     padrões e validação da seção "services" (Ollama, imagens)
  context.py      Context: PDF (pypdf), offset, relatório, ctx.data, intermediário, serviços
  document.py     Document: visões "text" e "pages"
  report.py       relatório (.relatorio.txt e .relatorio.jsonl)
  step.py         classe Step + registro (@register)
  text.py         normalize, compact, similar, marca de quadro ⟦Qn⟧
  headings.py     is_label, is_fake_heading, TABLE_KEYS
  profile.py      comando profile
  pdf/            leitura do PDF com pypdf: bookmarks, fonts, text, drawing, offset
  vision/         ollama (cliente), ocr (rapidocr), reader (auto|ocr|model), images (medidas de pixel)
  engines/        base (contrato), markdown (lê .md pronto), docling + docling_export
  steps/pre|process|post|output/   um módulo por passo
  steps/translate/                 passos da tradução (§5.27)
  glossary/       comando glossary: table (TSV), sources, content, align, stats, extract (§5.26)
  translate/      blocks, protect, lookup, direct, model, checks, cache (§5.27)
configs/default.json               ordem e parâmetros padrão
configs/translate.json             passos da tradução (motor markdown)
ferramentas/avaliar_traducao.py    avaliação da tradução contra a edição oficial (§5.27)
tests/                             testes (§7)
```

### 3.1 Fases e ordem

```
pre (análise do PDF) → engine.load (PDF → intermediário) → process (no intermediário)
    → engine.export (intermediário → Markdown) → post (no Markdown) → output (acabamento)
```

A ordem dos passos dentro de cada fase é a da lista `steps` da config
(`configs/default.json`; `python -m pdf2md steps` mostra). O pipeline **recusa**
uma config com passo, parâmetro ou tipo desconhecido, passo fora da ordem das
fases, dependência não satisfeita ou ordem que viola `after` — em vez de rodar
errado.

### 3.2 Contrato do passo (`step.py`)

Cada passo é uma classe registrada com `@register`, num módulo próprio em
`steps/<fase>/`, que declara:

| Atributo | Para quê |
|---|---|
| `name` | nome usado na config e no relatório |
| `phase` | `pre`, `process`, `post` ou `output` |
| `view` | `text` ou `pages`: a visão do `Document` que o passo usa (só documentação; a conversão é automática) |
| `params` | parâmetros com valor padrão; a config troca os valores; tipo errado ou nome desconhecido = erro |
| `requires` / `uses` | chaves de `ctx.data` exigidas / lidas se existirem (`None` se não) |
| `provides` | chaves que o passo grava em `ctx.data` |
| `after` | passos que, se habilitados, têm de rodar antes |
| `engines` | motores com que o passo funciona (obrigatório em `process`); com outro motor, o passo é pulado |

`run(ctx, doc)` recebe os parâmetros em `self.p` e devolve o `Document`
(post/output) ou `None` (pre/process). O passo escreve no relatório com
`ctx.report.add(msg)` / `ctx.report.review(msg)`. A docstring do módulo diz o
que entra, o que sai, os valores medidos e a seção deste guia.

**Para criar um passo:** novo módulo em `steps/<fase>/`, importado no
`__init__.py` da fase; entrada na lista de `configs/default.json`; teste;
seção em §5 e linha na tabela de §4.4.

### 3.3 Document e páginas

O `Document` tem duas visões intercambiáveis: `doc.text` (o Markdown inteiro) e
`doc.pages` (lista de `Page(pdf_page, lines)`, dividida nos marcadores de
página). A conversão só acontece quando um passo pede a outra visão, e a junção
recoloca os marcadores (`PAGE_MARKER`) com a página impressa. Um passo pode
alterar `page.lines` no lugar.

### 3.4 Motores

Contrato do Markdown exportado (`engines/base.py`): marcador de página antes do
conteúdo de cada página; títulos `#` (qualquer nível; os passos `post`
corrigem); tabelas Markdown; imagens `![...](<nome>_files/...)`; texto de
quadro com a marca `⟦Qn⟧` no fim de cada item (os passos de saída fazem o
callout).

- **`docling`** (`engines/docling.py`): `load` converte o PDF (TableFormer
  `accurate`, imagens das figuras e das páginas em escala 2) e cria o
  `DoclingState` em `ctx.intermediate` (documento, pasta de imagens,
  transcrições, contadores). `export` (`engines/docling_export.py`) exporta o
  documento **inteiro** de uma vez (não quebra tabelas/parágrafos na virada de
  página), põe cada transcrição no lugar da sua imagem, associa os blocos às
  páginas (página sem item = bloco vazio) e, página a página, acrescenta as
  imagens embutidas que o Docling não detectou e resgata páginas quase vazias
  pelo leitor de imagens. Essas duas etapas ficam no motor porque a numeração
  das imagens segue essa ordem intercalada; liga/desliga por
  `recover_missing_images` e `rescue_empty_pages`.
- **Ponto de retomada**: `--engine-set checkpoint_out=true` grava o
  `DoclingDocument` logo após a conversão (`<nome>.docling.json`, imagens
  embutidas); `--engine-set checkpoint_in=ARQ.docling.json` lê esse arquivo em
  vez de converter, e os passos seguintes rodam em segundos (precisa só do
  docling-core). Conferido em 2026-11-28 (Livro de Regras PDF 9–16, `--images
  ocr`): Markdown, relatório e imagens idênticos aos da conversão direta.
- **`markdown`** (`engines/markdown.py`): lê um Markdown pronto (comando `post`);
  sem intermediário, os passos `process` e os declarados só para `docling`
  (`move_boxes`) são pulados.
- **Outro motor** (Marker, PyMuPDF...): uma classe com `load`/`export` em
  `engines/`, registrada com `@register_engine`, que siga o contrato acima.
  Passos `process` são específicos de cada motor.

### 3.5 Serviços

`ctx.ollama` (cliente com novas tentativas, `vision/ollama.py`), `ctx.ocr`
(rapidocr carregado no primeiro uso, cache por imagem) e `ctx.image_reader`
(decide OCR × modelo, §5.15) são criados sob demanda a partir da seção
`services` da config, e compartilhados pelo motor e pelos passos.

## 4. Configuração

### 4.1 Formato

```json
{
  "extends": "default",
  "offset": "auto",
  "engine": {"name": "docling", "params": {"table_mode": "accurate"}},
  "services": {"ollama": {"model": "gemma:gen"}, "images": {"mode": "auto"}},
  "report": {"level": "review"},
  "steps": {
    "measure_fonts": {"params": {"threshold": 0.05}},
    "move_boxes": {"enabled": false}
  }
}
```

- `extends`: config base (nome em `configs/` ou caminho relativo ao arquivo).
- `steps` como **objeto**: altera passos da base, mantendo a ordem dela. Como
  **lista** (`[{"name", "enabled", "params"}]`): substitui a lista e a ordem.
- `engine`, `services` e `report` são mesclados com a base.
- `report.level`: `review` (padrão: o relatório só traz os `[REVISAR]`, com as linhas de detalhe de um item terminado em ":") ou `all`
  (todas as alterações). `tests.excerpts` usa `all`; os testes de regressão
  comparam o relatório inteiro, sem esse filtro.
- Linha de comando (§2) vale por cima de tudo. `python -m pdf2md config ...`
  mostra a config final.

Configs por livro (offset, limiar de fonte, passos desligados) ficam em
`configs/<livro>.json` com `"extends": "default"`.

### 4.2 Motor `docling` (parâmetros)

`table_mode` (`accurate`/`fast`), `do_cell_matching`, `images_scale` (2.0),
`num_threads` (8), `device` (`cpu`), `picture_area_threshold` (0.003 — o
padrão do Docling, 0.05, deixava figuras pequenas sem descrição no modo
`model`), `recover_missing_images`, `rescue_empty_pages`, `rescue_min_chars`
(40), `checkpoint_out`, `checkpoint_in`.

### 4.3 Serviços

| Chave | Padrão | Para quê |
|---|---|---|
| `ollama.url` | `http://localhost:11434` | |
| `ollama.model` | `gemma:gen` | modelo de visão/texto |
| `ollama.retries` | 3 | novas tentativas, com espera de 5 s e 15 s (§5.13) |
| `ollama.timeout` / `max_tokens` | 120 / 2500 | |
| `images.mode` | `auto` | `auto`, `ocr` ou `model` (§5.15) |
| `images.min_ocr_letters` | 40 | menos letras legíveis = desenho |
| `images.min_triage_score` | 0.8 | nota do OCR para contar a linha |
| `images.min_ocr_agreement` | 0.5 | fração das palavras do OCR que a transcrição deve ter |
| `images.min_transcription` | 30 | transcrição mais curta = legenda (mantém a imagem) |
| `glossary.*` | ver `steps` | pesos e limites do extrator de glossário (§5.26) |

### 4.4 Passos (ordem padrão)

| Passo | Fase | O que faz | Regras |
|---|---|---|---|
| `read_bookmarks` | pre | marcadores do PDF (título, nível, página) | §5.1 |
| `detect_repeated_lines` | pre | acha marcas d'água e cabeçalhos corridos | §5.10 |
| `detect_side_tabs` | pre | acha abas laterais giradas | §5.17 |
| `read_pdf_text` | pre | texto corrido do PDF (trava das uniões) | §5.18 |
| `read_embedded_images` | process | imagens embutidas: originais limpas e as que o Docling não viu | §5.5 |
| `split_jumped_text` | process | separa o item do Docling que juntou blocos de colunas diferentes | §5.23 |
| `detect_title_banners` | process | títulos desenhados sobre imagem; texto real coberto por figura (reinserido ou recuperado) | §5.14, §5.15, §5.22 |
| `handle_figures` | process | cada figura: título, ornamento, número de página, desenho ou transcrição | §5.4, §5.20 |
| `mark_boxes` | process | marca o texto de quadros flutuantes | §5.6 |
| `clean_characters` | post | pontilhados de índice e ícones de fonte | §5.16 |
| `remove_repeated_lines` | post | remove marcas d'água e cabeçalhos corridos | §5.10 |
| `remove_side_tabs` | post | remove abas laterais | §5.17 |
| `measure_fonts` | post | tamanho de fonte dos títulos | §5.3 |
| `fix_heading_levels` | post | nível dos títulos; falsos títulos e rótulos | §5.1–5.3 |
| `insert_missing_headings` | post | títulos dos marcadores que o motor perdeu | §5.1 |
| `rebuild_roll_tables` | post | tabelas de rolagem que viraram lista | §5.7 |
| `warn_misaligned_tables` | post | só avisa: tabela desalinhada | §5.7 |
| `warn_unrecognized_tables` | post | só avisa: tabela lida como texto | §5.19 |
| `move_page_markers_out_of_tables` | post | marcador de página sai do meio da tabela | §5.7 |
| `table_section_rows` | post | célula mesclada repetida vira negrito | §5.7 |
| `join_hyphenation` | post | palavras hifenizadas | §5.8 |
| `collapse_blank_lines` | post | no máximo uma linha em branco | — |
| `join_split_list_items` | post | item de lista partido | §5.21 |
| `join_split_paragraphs` | post | parágrafo partido por página/coluna | §5.18 |
| `warn_out_of_order` | output | só avisa: texto fora da ordem de leitura (depois de `move_boxes`) | §5.25 |
| `warn_missing_text` | post | só avisa: texto do PDF ausente do Markdown | §5.24 |
| `box_callouts` | output | quadros marcados viram callouts | §5.6, §5.20 |
| `move_boxes` | output | tira quadro do meio de frase (com o modelo) | §5.12 |

Offset automático e `profile`: §5.9 e §5.11. Ollama: §5.13.

Passos da tradução (`configs/translate.json`, comando `translate`, §5.27):

| Passo | Fase | O que faz |
|---|---|---|
| `split_segments` | post | Markdown → segmentos traduzíveis; protege a marcação em linha; `pages` |
| `glossary_lookup` | post | carrega o TSV e acha os termos em cada segmento |
| `translate_direct` | post | segmentos só de termos e números, sem o modelo |
| `translate_model` | post | o resto, em lotes, pelo Ollama; confere e tenta de novo; cache |
| `check_translation` | post | verificação final; falha → volta ao inglês com `[REVISAR]` |
| `assemble_translation` | output | recoloca a marcação; arquivo lado a lado opcional |

## 5. Regras e limites (por passo)

Todos os valores abaixo foram medidos em imagens/páginas reais dos livros de
teste (§6). Cada limite é um parâmetro do passo (`python -m pdf2md steps`); ao
mudar um, rode os testes (§7). A docstring de cada passo repete o essencial.

### 5.1 Títulos pelos marcadores do PDF (`fix_heading_levels`, `read_bookmarks`, `text.similar`)

- Nível = profundidade do marcador − nível base + 1. **Nível base**: a
  profundidade mais rasa com pelo menos 3 marcadores (ignora "Capa", nome do
  arquivo etc. no topo da árvore). No Numenera isso põe as Partes em `#`.
- Comparação título × marcador (`text.similar`): ignora acentos/pontuação e a
  marca `⟦Qn⟧`; ignora números finais ("ABYKOS 4 (12)" = "Abykos"); aceita
  prefixo se o menor tiver ≥ 60% do maior ("Androide" × "Androides" sim,
  "Golden" × "Golden City Brewery" não); aceita sufixo ("de Liderança" ×
  "Vantagens de Liderança"); senão, similaridade ≥ 0,88.
- Marcadores `[entre colchetes]` = quadros laterais (só o Livro de Regras de
  Deadlands usa).
- Título repetido no topo da página seguinte (cabeçalho de continuação) é
  removido.

### 5.2 Falsos títulos e rótulos (`headings.is_fake_heading`, `headings.is_label`)

Viram **texto comum**: cabeçalhos de tabela (`headings.TABLE_KEYS`: "d20 Efeito",
"Carta Resultado", "Valor", "Pen."...), preços (`$400`), linhas só de números,
linhas de perfil ("Movimentação:", "Atributos:"), linhas de atributos com 3+
pares "Abrev número" ("For 5, Des 4, Con 1..."), códigos curtos ("ND 1/4").
Exceção: "Bônus **De** Cobertura" é título real.

Viram **negrito**: rótulos terminados em ":" com até 4 palavras
("Habilidades Especiais:") e rótulos com valor numérico/código curto
("Nível de Medo: 4", "FEAR LEVEL: 2"). "Tabela 1-2: Raças" **não** é rótulo.

**Rótulo de parte** (`fix_heading_levels.join_part_labels`, 2026-11-28): "PARTE
2:" (em negrito ou texto simples) seguido só de linhas em branco e de um título
é juntado a ele: `**PARTE 2:**` + `# PERSONAGENS` → `# PARTE 2: PERSONAGENS`
(Numenera PDF 22 e 222). Palavras aceitas em `part_label_words` (PARTE, PART,
CAPÍTULO, CHAPTER, LIVRO, BOOK) + número arábico ou romano + ":". Sem ":" não
junta: "CHAPTER 1" + "# Colorado" (Hell on the High Plains) fica como está.
Nenhuma saída de referência dos 4 livros muda.

### 5.3 Títulos pelo tamanho da fonte (`measure_fonts` + `pdf/fonts.py`)

Usado para títulos que não estão nos marcadores, e para tudo quando o PDF não
tem marcadores.

- Tamanho de cada título = tamanho efetivo da fonte no trecho do PDF com o
  mesmo texto (pypdf `visitor_text`, mesma página ±1).
- Com marcadores: calibra tamanho → nível pelos títulos que estão nos
  marcadores (votação).
- Sem marcadores: ranking só dos tamanhos dos **títulos** detectados pelo
  Docling (não de todo o texto: com todo o texto, capitulares e números de
  página geravam 20 "níveis" e a concordância caía a 1%). Tamanhos próximos
  (< 4%) são agrupados; só grupos com ≥ `measure_fonts.threshold` (3,5%) dos títulos
  ganham nível próprio (2, 3, 4...); os raros herdam o do grupo mais próximo.
- Um título fora dos marcadores não pode ocupar um nível que os marcadores
  cobrem: fica um abaixo do último título dos marcadores (ex.: Hell on the
  High Plains — cidades nos marcadores em `##`, locais dentro delas em `###`).
- **Abertura de capítulo sem marcador**: "CAPÍTULO"/"CHAPTER" e/ou um número
  sozinho no topo da página, logo antes do título → `#` (Tormenta 20).
- Sem nenhuma pista: nível relativo ao título anterior, `[REVISAR]`.

Concordância medida do modo só-fonte com o modo marcadores: Livro de Regras
68%, Compêndio 69%, Savage Worlds 31% (lá um nível real de títulos de 21 pt
tem frequência parecida com a de títulos decorativos de outro livro; só a
frequência não separa os dois casos).

### 5.4 Figuras detectadas pelo Docling (`handle_figures`, `vision/reader.is_valid_transcription`)

Prompt de triagem (`PROMPT_TRIAGE`): o modelo transcreve o texto da imagem
ou responde DESENHO; pede para ignorar palavras cortadas nas bordas.

| Situação | Resultado |
|---|---|
| Menor que `handle_figures.min_side_px` (48 px) ou `handle_figures.min_page_area` (0,3% da página) | ignorada (ornamento) |
| Lado maior até `handle_figures.page_number_max_side` (200 px) e o único texto real do PDF dentro dela é o número da página impressa | ignorada (número de página desenhado; Numenera "224", "276": 134–136 px; o retrato com "27" no canto, 284×450, fica) |
| Tem texto real do PDF (§5.15, item 2) | **nunca** é transcrita: fica como desenho |
| Docling não descreveu (antes: limiar padrão de 5% da página) | reenvia ao Ollama |
| DESENHO, vazia, < `services.images.min_transcription` (30 caract.) ou só fragmentos | **salva a imagem** (na dúvida, mantém) |
| Transcrição de verdade | entra o texto no lugar exato da imagem |

- "Só fragmentos": < 5 palavras, ou > 50% de palavras com ≤ 3 letras, ou
  linhas com média < 12 caracteres (ex.: "ing, but, m a, ave...": pontas do
  texto que contorna a ilustração).
- Mesma imagem em ≥ `handle_figures.repeat_ornament` (4) figuras → um arquivo só.
- **Troca pela original do PDF** (`handle_figures.match_embedded`): se uma imagem embutida na
  mesma página tem proporção parecida (±12%) **e** semelhança visual ≥
  `handle_figures.embedded_min_similarity` (0,45; correlação de miniaturas 24×24 em cinza), salva a
  original (limpa, com transparência) no lugar do recorte. Medido: soldado
  recorte × original = 0,64; cabeçalho de capítulo × uma peça dele = −0,23.
- A descrição do Docling é limpa da figura (senão "DESENHO" aparece solto na
  saída); exporta com `include_annotations=False`.

### 5.5 Imagens embutidas no PDF (`read_embedded_images`)

Servem para trocar recortes pela original (§5.4) e para recuperar ilustrações
que o Docling não detectou (ex.: soldado sobre o fundo de pergaminho no Hell
on the High Plains). Posição de cada imagem: comandos `Do` do pypdf, na ordem
de desenho (só usada se a contagem bate com `page.images`).

Descartadas (não são conteúdo):

| Regra | Pega | Valor |
|---|---|---|
| Repetida em 3+ páginas | tarjas, molduras, faixas | |
| Menor lado < 120 px | ornamentos | |
| Proporção da página e largura > 1000 px | fundo de página inteira | |
| Proporção > 4:1 | faixas decorativas | |
| Contraste (desvio de cinza) < 18 | fita, papel liso | fita 10,5; ilustrações 49–90 |
| ≥ 100 caract. de texto na área central (sem 15% de margem) | papel de fundo de quadro | |
| Uniformidade ≥ 0,95 (pixels com o mesmo cinza ±14) | sombras de quadro, fita | sombras/fita 1,00; ilustrações 0,10–0,89 |
| Coberta ≥ 80% por imagem desenhada depois | camadas de fundo | |
| Cobre ≥ 100% da página (sangria) e uniformidade ≥ 0,45 | couro/moldura de página | couro 0,60; moldura 0,59; ilustração de página inteira 0,23 |
| Cobre ≥ 60% da página e ≥ 30 caract. de texto na área central | fundo de página com texto | |

Recuperadas = as que sobram, não usadas na troca e cujo centro não cai dentro
de uma figura que o Docling já capturou. Também passam pela triagem do modelo.
Vão para o **fim do bloco da página** (o pypdf não dá a posição no texto).

### 5.6 Quadros flutuantes (`mark_boxes`, `box_callouts`)

Conservador: errar para menos não piora nada; errar para mais embrulha texto
principal num callout. O texto **não é movido**.

Um grupo de itens de texto vira quadro se:

- está **inteiro** dentro de uma imagem de fundo (nem minúscula, nem da página
  toda); com imagens sobrepostas (sombra + papel), vale a **maior**; **e**
- tem ≥ `mark_boxes.min_chars` (150) caracteres (exclui faixas de título); **e**
- o **primeiro** item é um título curto, em família de fonte diferente da do
  corpo (Astango, RiversideTexture...) ou marcado como título pelo Docling; **e**
- os itens são **contínuos** na ordem de leitura (sem texto principal no
  meio — isso eliminou o falso positivo da ilustração de fundo da página do
  Elfo, no Tormenta 20);
- **ou** contém o título de um marcador `[entre colchetes]`.

Aprendizado: o **corpo** dos quadros usa a mesma fonte do texto principal
(Book Antiqua no Deadlands, Palatino no Savage Worlds); só o título difere.

A marca `⟦Qn⟧` vai no **fim** do texto do item (no início atrapalharia a
detecção de títulos e tabelas); `text.normalize`, `headings.is_label`, `headings.is_fake_heading` e
`text.similar` a ignoram; `box_callouts` e o relatório a removem.

### 5.7 Tabelas

- `rebuild_roll_tables`: cabeçalho curto ("d20 Efeito", ou "Valor" +
  "Habilidade" em duas linhas) + itens `- N texto` → tabela de 2 colunas.
  Trata: título real entre as duas metades do cabeçalho (fica acima), linhas
  de continuação (minúscula), valor deslocado ("- 11" sozinho + texto no
  parágrafo seguinte; valor solto no fim, como o 12 da Tabela de Lesões),
  sub-rolagens "Role 1d6:" na mesma célula com `<br>`, cartas de baralho
  (Dois…Ás, Curingas). Sempre `[REVISAR]`.
- `table_section_rows`: linha com o mesmo texto em todas as células
  (célula mesclada no PDF, "Corpo a Corpo - Leves") → negrito na 1ª célula.
- `warn_misaligned_tables`: **só avisa** — coluna numérica com muitas
  células vazias, ou dois números numa célula ("49 50"). Não corrige porque
  seria preciso inventar valores (ex.: Lista de Cifras do Numenera, sem os
  números 1–20).
- Marcadores de página que caem dentro de uma tabela vão para depois dela.

### 5.8 Hifenização (`join_hyphenation`)

"deser-" + "tam" entre parágrafos/itens, e "bra- vamente" dentro da linha.

### 5.9 Offset automático (`pdf/offset.estimate_offset`, `pdf/text.sample_pages`)

- Amostra de ~37 páginas entre 5% e 95% do PDF. Em cada uma, as linhas do
  `extract_text` que são só um número de 1 a 3 dígitos votam em
  `página do PDF − número` (só diferenças de 0 a 59).
- Offset = diferença mais votada. "Divergente" = página com número em que
  nenhum candidato bate com o offset escolhido; listada no perfil e como aviso.
- Medido (2026-11-28): Compêndio 2 (37/37), Hell on the High Plains 2 (36/36),
  Livro de Regras 2 (34/34), Savage Worlds 2 (36/36, estável), Numenera 1
  (37/37), Tormenta 20 6 (35/36; PDF 20 divergente — página de abertura).
- Sem números encontrados: `auto` aborta e pede o offset à mão.

### 5.10 Marcas d'água e cabeçalhos corridos (`detect_repeated_lines`, `remove_repeated_lines`)

Detecção no PDF (amostra de até 60 páginas; PDFs com menos de 10 páginas não
são analisados), por linha de texto agrupada pela altura (`pdf/text.lines_with_position`),
de 4 a 80 caracteres, números trocados por `#`:

| Tipo | Critério | Remoção no Markdown |
|---|---|---|
| marca d'água | em ≥ `watermark_min` (80%) das páginas | de qualquer ponto da linha (espaços flexíveis, sem diferenciar maiúsculas); linha que sobra vazia (ou só `##`) sai |
| cabeçalho corrido | em ≥ `header_min` (35%) das páginas **e** ≥80% das ocorrências na mesma altura da página (tolerância `height_tolerance` = 2%) | só a linha inteira; **nunca** um título, nem linha seguida de título (abertura "CAPÍTULO 3" + "# Magia"); título igual é mantido e vira `[REVISAR]` |

- Nunca entram: números puros, textos com dado (`d6`), com `: N` ou terminados
  em `:` (perfis, "Habilidades Especiais:").
- Medido: cabeçalhos corridos 41–62% das páginas (Deadlands, Savage Worlds,
  na lateral girada — por isso o critério é altura constante, não margem);
  marca d'água do Tormenta 20 100%; perfis de criatura até 22%; rótulo
  "REFERÊNCIA" do Numenera 51%, mas em alturas variadas → **não** removido.
- Relatório: `[REVISAR]` com o texto e quantas vezes saiu; para marca d'água o
  texto **não** é repetido (traz nome/e-mail do comprador), só o tamanho.
  `mask` troca e-mails por `<e-mail>` em qualquer texto mostrado.
- Efeito na regressão: Hell on the High Plains +1 ("DEADLANDS: THE WEIRD WEST").

### 5.11 Modo perfil (comando `profile`)

Só pypdf, segundos (Numenera, 417 págs.: ~18 s). Mostra: páginas e tamanho;
marcadores por nível, quantos entre colchetes e amostra da árvore; offset
estimado e divergências; fonte do corpo, famílias e tamanhos maiores que o
corpo (candidatos a título); imagens por página, fundos de página inteira e
páginas quase sem texto (amostra de 30); textos repetidos que serão removidos;
comando sugerido e trechos para teste rápido (inclui um com quadro, se houver
marcador entre colchetes).

### 5.12 Quadros que partem frases (`move_boxes`)

- Candidato: parágrafo A (texto corrido) **sem** pontuação final, seguido de um
  ou mais callouts (e marcadores de página) e de um parágrafo B que começa com
  minúscula.
- Para cada candidato, pergunta ao modelo (`PROMPT_CONTINUITY`, via
  `Ollama.ask`) se B continua a frase de A. Só `SIM` move: une A+B
  (sem espaço se A termina em hífen) e põe o(s) callout(s) logo depois.
  Resposta vazia, `NÃO` ou outra coisa: não mexe. Tudo vai ao relatório.
- Limite `move_boxes.max_queries` = 40 por conversão. Erro nesta etapa não
  derruba a conversão (só avisa).
- `max_tokens` = 400: com 10, o gemma:gen devolvia resposta vazia.
- Medido com gemma:gen: frase claramente partida → SIM; casos ambíguos → vazio
  (não move). O marcador de página que estava entre o quadro e B fica depois
  do quadro (o texto de B pode ficar antes do marcador da sua página).

### 5.13 Novas tentativas no Ollama (`vision/ollama.py`)

`services.ollama.retries` = 3, com espera de 5 s e 15 s. Vale para imagens
(`Ollama.describe_image`) e texto. A descrição de imagens feita **pelo
Docling** (`PictureDescriptionApiOptions`) não passa por aqui.

### 5.14 Títulos sobre imagem (`detect_title_banners`, `figure_lines`, `banner_text`)

Muitos títulos de capítulo e de seção são desenhados sobre uma arte, como
"COMEÇANDO", "CAPÍTULO UM / PERSONAGENS" e "ANCESTRALIDADES" no SWADE. O Docling
trata a faixa como figura e o título some do Markdown. Um título nunca mistura
texto real com texto lido na imagem:

1. **Texto real do PDF dentro da caixa da figura.** É lido com o pypdf, sem as
   linhas de cabeçalho corrido, marca d'água ou número de página. O texto só vira
   título se cumprir todas as condições:
   - até 60 caracteres e 3 linhas;
   - não começa com letra minúscula;
   - não termina com pontuação de frase;
   - o Docling ainda não o exportou;
   - sem marcador, não é falso título (`headings.is_fake_heading`) nem termina em
     número (`refuse_trailing_number`, `ends_in_number`): "Montante 5 shins" (linha
     de tabela sobre a ilustração, Numenera PDF 97) e "Criação, p.117" (referência
     de margem, PDF 275) viravam título e a ilustração sumia. "CAPÍTULO 1",
     "PARTE 2" são aceitos. Medido: nenhum título verdadeiro dos trechos termina
     em número.

   As linhas são lidas com `figure_lines`: um trecho idêntico a outro já lido na
   mesma posição (até `duplicate_tolerance` = 1 pt) é descartado (o Tormenta 20
   desenha legendas duas vezes, contorno + preenchimento: "Vallen e Drikka.
   Vallen e Drikka."), e trechos com o mesmo x ficam na ordem de desenho, colados
   sem espaço extra (antes eram ordenados pelo texto: "Você é peri- redrimm." em
   vez de "redrimm. Você é peri-"; "Rei" + "-" saía "Rei -").

   Se houver mais de 5 linhas ou 120 caracteres, a figura é um quadro ou um balão
   de fala: nada é feito e o OCR não é usado. Quando há várias linhas, o OCR serve
   só para descartar o texto **escondido** sob a arte (no SWADE, o cabeçalho
   "A QUALQUER HORA, EM QUALQUER LUGAR" fica coberto pela faixa do capítulo 1).
2. **Figura sem nenhum texto no PDF → OCR (rapidocr).** O texto lido precisa ser
   curto e nítido (nota de 0.9 ou mais) e não pode ser citação. Além disso, uma
   destas duas condições precisa valer:
   - o mesmo modelo de faixa (tamanho com variação de ±8%) se repete em 3 ou mais
     figuras;
   - o texto corresponde a um marcador da página.

   Isso exclui logotipos, placas e citações, que aparecem uma vez só.

   Sem marcador, a faixa também precisa ser larga: largura de pelo menos 2,5 vezes
   a altura (`detect_title_banners.min_aspect_without_bookmark`). O texto lido não pode começar com minúscula nem
   ter hífen. Motivo: no Livro de Regras, placas de cidade ("WELCOME TO DODGE",
   proporção 2:1) e logotipos quadrados das ferrovias se repetiam 3 a 5 vezes e
   viravam título.

A figura é trocada pelo título. O nível vem do marcador quando ele existe. Sem
marcador, o nível sai do tamanho da faixa: 10% ou mais da página dá `#`, menos
dá `##`. Depois, `fix_heading_levels` ainda ajusta o nível. Cada título encontrado
fica registrado no relatório. Se o rapidocr ou o onnxruntime não estiverem
instalados, só o OCR fica desligado; a leitura do texto real continua funcionando.

### 5.15 Leitura das figuras: `--images auto|ocr|model` (`vision/reader.ImageReader`)

Cada figura passa por esta ordem:

1. **Faixa de título** (§5.14): vira título.
2. **Texto real do PDF coberto pela figura**: as linhas do PDF dentro da caixa
   que o Docling não exportou saem do PDF, nunca de uma transcrição.
   - **Reinseridas no parágrafo** quando o PDF mostra onde estavam
     (`splice_into_items`): os `splice_context` (20) caracteres compactos antes e
     depois das linhas, no texto do PDF, aparecem colados num único item do
     Docling (a lacuna); ou o trecho é o fim de um item sem pontuação final e
     começa em minúscula; ou é o começo de um item que começa em minúscula.
     Ex.: Tormenta 20 PDF 28 (Elfo), "Depois, por conta ⟂ de um estratagema de
     Glórienn, antiga Deusa dos Elfos, os membros da raça que não ficaram
     espalhados pelo Rei- ⟂ nado foram escravizados" (antes o modelo transcrevia a
     figura e perdia duas linhas e meia). `[REVISAR]` com o ponto da inserção.
   - **Recuperadas logo abaixo da imagem** as que não têm lugar certo (legendas,
     balões, notas de margem). Com 40 letras reais ou mais na figura, os
     parágrafos são separados pela pontuação final mais o recuo, pelo salto
     vertical, pela mudança de coluna (a linha sobe na página) ou por uma linha
     curta em maiúsculas (que vira `##`); com menos, sai uma linha de texto simples
     (sem `##`: as regras de título já a recusaram), ex. a referência de margem
     "Criação, p.117" sobre um ícone (Numenera PDF 275). `[REVISAR]`.
   - Figura com 40 letras reais ou mais, ou com alguma linha reinserida ou recuperada, **nunca**
     vai ao OCR/modelo para transcrição: fica como desenho, mesmo que todo o texto
     já tenha sido exportado (antes, com metade ou mais exportada, ia ao modelo).
   - "Já exportada": a linha (compacta) está no texto de um item da página ou de
     uma linha de tabela (células da linha juntas: "Montante 5 shins"). Linha
     curta (< `min_exported_match` = 15 caracteres) aparece por acaso em qualquer
     parágrafo, então precisa ser igual a um item ou linha de tabela inteira, ou
     estar dentro da caixa de um item que a tenha,
     ou aparecer colada a uma vizinha longa que já foi exportada (as caixas do
     Docling podem ser menores que o parágrafo). Caso medido: legenda "Humanos são
     / os escolhidos / dos deuses" (Tormenta 20 PDF 25), que repete palavras do
     parágrafo e perdia duas linhas.
   - Motivo: no SWADE (pág. 11), o modelo "transcreveu" um parágrafo que o Docling
     tinha engolido. O PDF diz "concede" e "$500"; a saída trazia "fornece" e
     "100 moedas".
3. **Imagem sem texto real**, conforme `--images`:
   - `auto` (padrão): o OCR faz a triagem. Com menos de 40 letras legíveis, a figura
     é desenho e o modelo não é consultado. Com mais, o modelo transcreve e o OCR
     confere a transcrição: se menos de 50% das palavras do OCR aparecem nela, o
     caso vai para o relatório como `[REVISAR] possível alucinação`.
   - `ocr`: o modelo nunca é usado, nem em `move_boxes`. Uma imagem com texto é
     transcrita pelo OCR e marcada para revisão. O OCR erra acentos e fontes
     estilizadas.
   - `model`: o comportamento antigo. O Docling manda todas as figuras ao modelo.

A descrição de figuras pelo Docling (`do_picture_description`) só fica ligada no
modo `model`.

Medição no SWADE, páginas 8 a 50 do PDF:

| Modo | Tempo | Consultas ao modelo |
|---|---|---|
| `model` | 330 s | todas as 17 figuras |
| `auto` | 154 a 175 s | 5 |
| `ocr` | 94 s | nenhuma |

### 5.16 Caracteres estranhos (`clean_characters`)

Medido nos 3 livros Deadlands/SWADE (2026-11-28):

| Sequência | O que é | Tratamento |
|---|---|---|
| `�����` (3+ U+FFFD, às vezes após ``) | pontilhado do índice ("Novas Vantagens����18") | vira um espaço |
| ``, `` | ícone de marcador de lista ("-  Texto") | removido |
| `` | ícone antes de perícia ("#### ATLETISMO") | removido |
| ``, `` e demais códigos de controle C0/C1 | ícones e separadores de fontes especiais | removidos |
| `�` isolado | letra perdida (não se sabe qual) | **mantido** e listado como `[REVISAR]` (até 20 exemplos) |

Os espaços duplos criados pela remoção são reduzidos, exceto em linhas de tabela.
Totais na reconversão: Livro de Regras 57 pontilhados + 940 ícones; SWADE 41 + 514;
Compêndio 9 + 282. Nenhum `�` isolado sobrou.

### 5.17 Abas laterais giradas (`detect_side_tabs`, `remove_side_tabs`)

As abas de capítulo na borda da página ("CAPÍTULO 1" no SWADE, "TERRA DE NINGUÉM"
no Livro de Regras, "RELÍQUIAS" no Compêndio) são texto **girado 90°** no PDF
(matriz de texto com `a = 0` e `b ≠ 0`). Mudam a cada capítulo, então não atingem
o limite de 35% dos cabeçalhos corridos (§5.10).

- Aba = texto girado, de 3 a 60 caracteres, presente em **3 ou mais páginas**
  (`detect_side_tabs.min_pages`). Medido: só as abas passam; textos girados de créditos
  ("RETROPUNK PUBLICAÇÕES") aparecem em 1–2 páginas.
- Remove só a **linha inteira** igual à aba **daquela página** (também como título
  ou em negrito).
- Um título só sai se **não** houver marcador do PDF com o mesmo texto naquela
  página (abertura de capítulo), nem quando ele **termina um título partido**:
  a linha de título logo acima mais ele estão contidas num marcador da página
  ("REGRAS DOS" + "CAMPOS DE CAÇA", marcador "Regras dos Campos de Caça",
  Compêndio PDF 79; `keep_bookmark_parts`). Só estar contido num marcador não
  basta: a aba "SAVAGE WORLDS" está em muitos marcadores do SWADE.
- Cada remoção vai para o relatório.

### 5.18 Parágrafos partidos (`join_split_paragraphs`)

Junta A + B quando:

- A é parágrafo comum (sem título, lista, tabela, quadro, imagem, marcador) **ou
  uma lista** cujo último item ficou aberto ("- AGWÉ: … Aqueles que são
  conduzidos" + "por Agwé são…"), com 30+ caracteres na última linha;
- A termina sem pontuação final (letra, número ou vírgula);
- B é parágrafo comum e começa com **minúscula**;
- entre os dois só há linhas em branco ou marcadores de página;
- os dois estão no mesmo quadro (`⟦Qn⟧`), ou ambos fora de quadro;
- **trava do PDF** (`pdf/text.neighbors_in_pdf`): os últimos 20 caracteres de A (compactos)
  têm de aparecer no texto do PDF seguidos, a até 250 caracteres, pelos primeiros
  20 de B. Sem isso, não une.
  - Motivo: no SWADE pág. 17 ("Pequenino", texto em volta de figura) a regra sem
    trava juntou "Medem cerca de um" + "em seu cenário", que não são vizinhos.

Os marcadores de página pulados vão para **depois** do parágrafo unido: a página
citada passa a ser a do início do parágrafo.

Tudo vai para o relatório: cada união (`…fim de A ⟂ início de B…`) e cada união
recusada pela trava. Medido na reconversão: Livro de Regras 63 unidas / 2
recusadas; Compêndio 40 / 0; SWADE 45 / 10 (no SWADE o pypdf lê quadros laterais
no meio da coluna, então várias continuações certas ficam a mais de 250
caracteres e são recusadas, e isso é aceitável). Conferidas por amostragem,
inclusive no Hell on the High Plains (inglês): nenhuma união errada.

**Trava pela posição** (`join_split_paragraphs.position_check`, **desligada** por
padrão; 2026-11-28): só quando a trava do texto falha. A é a linha mais baixa da
sua coluna (entre as de mesma fonte e tamanho; tolerância
`position_tolerance` = 2 pt) e B a mais alta da coluna **seguinte**: mesma
página, A na metade esquerda e B na direita; ou página seguinte, A na última
coluna (ou página de coluna única) e B na primeira. Mesma fonte (nome) e
tamanho. A união vai ao relatório numa lista própria ("confirmadas pela
POSIÇÃO"). Medido: nas 4 referências, 4 uniões novas (as 4 recusas do SWADE:
"…com pouca força física, ⟂ mas que…", PDF 78; "Isso ajudará ⟂ as personagens",
PDF 242) e as 2 recusas que eram uniões **erradas** continuam recusadas (Livro
de Regras PDF 135: no PDF "…deixando Kang como vencedor e" continua com "Kwan
como um cadáver"; Compêndio PDF 75: "…até a" continua com "fertilidade"; nas
duas, A não está no pé da coluna). Na conversão completa do SWADE
(`saida_livros/`), 7 uniões, todas certas (3 com B no topo da página seguinte,
depois de um quadro que o pypdf lê no meio: "por 1 Ponto ⟂ de Poder cada", PDF
205–206). O "Pequenino" continua recusado. Ligar: `--set
join_split_paragraphs.position_check=true`.

### 5.19 Aviso de tabela não reconhecida (`warn_unrecognized_tables`)

Não altera nada. Avisa por página quando há:

- uma linha (sem `#`, `-`, `*` ou `:`) de 2 a 10 palavras com 2+ nomes de coluna
  conhecidos (`COLUMN_WORDS`: custo, peso, tamanho, manob, vel, resistência…),
  pelo menos 40% das palavras; ou
- 3+ valores soltos em linhas próprias ("2", "$400", "- 19 km/h", "11 (2)").

Pega os casos que o usuário apontou no Livro de Regras: veículos (pág. 36), roupas
(38), Favores (62). Falso positivo conhecido: índice remissivo (Compêndio PDF 117).

### 5.20 Ornamentos de quadro (`handle_figures.frame_ornament`) e título partido do quadro

- Os arabescos dos cantos dos quadros (ex.: "O Efeito Morgana") passavam pelo
  filtro de ornamento (48 px) e entravam no meio do callout, quebrando-o.
- Agora é descartada a figura com:
  - lado maior até 100 px (`frame_ornament_max_side`; medido: cantos 80–90 px,
    logotipos e código de barras dos créditos 110–115 px);
  - centro dentro (folga de 15 pt) de uma caixa de fundo de quadro do PDF
    (`pdf/drawing.background_boxes`);
  - até 2 letras legíveis pelo OCR (`frame_ornament_max_letters`).
- Sem caixa de fundo ou sem OCR, não decide (mantém a imagem).
- Teste: Livro de Regras PDF 8–12 → 4 ornamentos de quadro descartados, quadro
  inteiro.
- `box_callouts` junta título partido em dois no começo do quadro ("## O
  EFEITO" + "## MORGANA" → `> [!note] O EFEITO MORGANA`) quando as duas partes
  estão em maiúsculas e têm até 40 caracteres.

### 5.21 Itens de lista partidos (`join_split_list_items`)

- O Docling às vezes parte um item de lista em dois "- " ("- Armadura +4: A
  barata tem uma" + "- concha dura.").
- Une ao anterior o item que começa em **minúscula**, quando o anterior tem
  15+ caracteres (`join_split_list_items.min_item_length`) e termina em letra, dígito ou vírgula,
  com o mesmo prefixo (`- ` ou `> - `) e fora de marca de quadro.
- Item seguinte em maiúscula **não** é unido: "Aumentar um Atributo…, ou" +
  "Escolher uma Vantagem" são opções diferentes (medido nas saídas completas).
  Casos como "- Destemido: Imune a Medo e" + "- Intimidar." ficam partidos.
- Mesma trava do PDF de §5.18; uniões e recusas vão para o relatório. Roda antes
  de `join_split_paragraphs`.
- Medido na regressão: 56 uniões, nenhuma errada; 2 recusadas.
- **Continuação em maiúscula** (`join_split_list_items.uppercase_continuation`,
  **desligada** por padrão; 2026-11-28): também une quando A tem o padrão
  "Nome: texto" e termina sem pontuação, e B começa em maiúscula, tem até
  `uppercase_max_length` (40) caracteres, não tem ":" e termina em ponto; com a
  mesma trava do PDF. Lista própria no relatório ("continuação em MAIÚSCULA").
  Medido nas 4 referências (com o limite em 200, para ver a fronteira): 13
  uniões, todas certas, o maior B com 31 caracteres ("Robusto: Um segundo
  resultado de ⟂ Abalado não causa um Ferimento.", "…ignoram penalidades de
  iluminação por ⟂ Penumbra ou Escuridão.", "Fearless: Immune to Fear and ⟂
  Intimidation."). "…, ou" + "Escolher uma Vantagem" não entra (A sem "Nome:", B
  sem ponto). Ligar: `--set join_split_list_items.uppercase_continuation=true`.

### 5.22 Título sobre imagem pela metade

- Se a caixa da figura cobre só a 1ª linha de um título que o Docling já exportou
  na página ("ARQUÉTIPOS DO" de "ARQUÉTIPOS DO VELHO OESTE", Livro de Regras
  PDF 19), o pedaço não vira título (`detect_title_banners`).
- Só conta um **título** exportado (item `section_header`/`title` do Docling).
  Antes valia qualquer texto de até 120 caracteres, e "Armas" (Tormenta 20 PDF
  148) era recusado porque "Armas Simples. Armas de manejo fácil…" começa com
  "Armas"; idem "Masmorras" (PDF 292). Os dois títulos desenhados agora saem.

### 5.23 Blocos de colunas diferentes num item só (`split_jumped_text`)

- O Docling às vezes junta num item a assinatura do pé de uma coluna e o
  parágrafo do topo da outra: "- Broktar Hellpipes, anão bardo O povo mais
  numeroso em Arton…" (Tormenta 20 PDF 25). Não é `format_real_text` nem
  `join_split_paragraphs`: o item já vem assim.
- Separa em dois parágrafos (o texto não muda) quando:
  - o texto do PDF dentro da caixa do item é exatamente o **começo** do item, e
    sobram `min_rest` (40) caracteres compactos ou mais;
  - o resto começa, no PDF, **acima** do topo da caixa (`min_rise` = 6 pt): a
    leitura subiu para outra coluna;
  - a fonte predominante (nome com estilo, por caracteres) do bloco da caixa é
    diferente da do resto (`font_sample` = 100 caracteres): assinatura em itálico
    × corpo.
- Medido nos 12 trechos: os casos em que o resto sobe de coluna com a mesma fonte
  são parágrafos que continuam no topo da coluna seguinte (Tormenta 20 PDF 24, 26,
  28); "(veja o" + "Capítulo 8: Recompensas). Algumas criaturas…" (PDF 290) começa
  com uma referência em itálico, mas a fonte predominante do resto é a do corpo.
  Nenhum é separado. Separados: Tormenta 20 PDF 25 (Broktar) e Numenera PDF 24
  (nota de margem "Pode ser útil pensar na Margem…" colada a "Você não é obrigado
  a"). Cada separação vai ao relatório como `[REVISAR]`.

### 5.24 Aviso de texto do PDF ausente (`warn_missing_text`)

Não altera nada. Último passo do `post`: compara, página a página, as linhas do
texto do PDF (pypdf `extract_text`, guardado por `read_pdf_text`) com o Markdown
compacto das páginas em volta (`page_window` = ±3: tabela que atravessa páginas
é exportada inteira na primeira; no SWADE PDF 21–23 a janela ±1 dava 33 linhas
"ausentes" que estavam lá).

- Cada linha é coberta pelos maiores trechos de palavras seguidas que aparecem
  no Markdown; trecho com menos de `min_match` (12) caracteres compactos não
  conta (palavras curtas aparecem por acaso em qualquer página).
- Palavras não cobertas em sequência, atravessando linhas, formam um trecho
  ausente. Dentro dele, descontam-se os caracteres que fazem parte de um pedaço
  de 12+ caracteres presente no Markdown (palavras grudadas pelo PDF: o título
  desenhado duas vezes "OFICIAIS NÃO-COMISSIONADOSOFICIAIS").
- Avisa `[REVISAR] texto do PDF ausente do Markdown (N caract.)` com o começo
  do trecho, se sobram `min_missing_chars` (30) ou mais; no máximo
  `max_review_items` (40) linhas, e uma linha de resumo.
- Nunca aparece no aviso: linha com marca d'água ou cabeçalho corrido
  (`detect_repeated_lines`; dados pessoais), aba lateral, linha que se repete em
  `repeat_pages` (3) páginas do trecho, texto desenhado duas vezes (contorno +
  preenchimento, Tormenta 20: "Construção de Construção de").

Medido em 2026-11-28 (trechos ausentes com 30+ caracteres):

| Conversão | Avisos | O que são |
|---|---|---|
| 12 trechos da rodada real de 2026-11-28 (modo `auto`, antes das correções de §5.15) | 4 | todos verdadeiros: fim do glaive (Numenera PDF 29), legenda "Golinda e Ingram…" (Tormenta 20 PDF 26), trecho do Elfo "de um estratagema de Glórienn" (PDF 28; hoje reinserido, §5.15), números da Lista de Cifras (Numenera PDF 276, tabela desalinhada, §5.7) |
| Numenera PDF 22–30 com o código atual (checkpoint) | 0 | o fim do glaive agora sai abaixo da imagem (§5.15) |
| o mesmo trecho com 3 trechos apagados de propósito | 3 | os 3 |
| SWADE inteiro (conversão antiga de `tests/reference/`) | 19 | balões de fala das personagens (Red, Gabe), créditos/ISBN, a seção "Pequenino" (PDF 19, §8), uma linha de tabela de veículos (falso) |
| Livro de Regras inteiro | 4 | parágrafo do Domínio (PDF 94) e balão (99) perdidos; índice remissivo (223, falso) |
| Compêndio inteiro | 4 | ficha catalográfica (PDF 4); índice (117, falso) |
| Hell on the High Plains inteiro | 6 | fichas de personagem pronto (PDF 7) e quadro "OPERATION FOWLER SPOILERS" (61) perdidos |

Com o limite em 20, entram mais linhas de índice, de tabela com números e de
créditos (falsos ou sem valor); com 40, o fim do glaive (34) escaparia.
Falsos positivos conhecidos: índices remissivos e linhas de tabela cujas
colunas o Docling leu em outra ordem.

### 5.25 Aviso de texto fora de ordem (`warn_out_of_order`)

Não altera nada (lê uma cópia das páginas, como §5.24). Roda na fase `output`,
depois de `move_boxes` (§5.12), para não avisar de uma frase partida por quadro
que o modelo já reuniu; o cabeçalho de callout conta como título e o corpo é
lido sem o `> `. Cada bloco do Markdown
(linha de parágrafo, item de lista, título; não tabela nem imagem) com 40+
caracteres compactos é procurado no texto pypdf da sua página (±1). Se o que
vem logo antes do começo dele no PDF é o fim do bloco anterior no Markdown (ou
dos dois anteriores, para linhas curtas como "Persuadir d12"), está em ordem.
Senão:

1. **Pedaços do mesmo trecho em ordem trocada**: o fim do próprio bloco
   (`min_self` = 12 caracteres compactos) vem logo antes do começo dele no PDF.
   Caso-base: "Pequenino" (SWADE PDF 19), "metro de altura, … Medem cerca de um".
2. **Frase continua em outro lugar**: outro bloco, a até `scan_blocks` (80)
   blocos, termina sem pontuação final logo antes no PDF. Bloco que começa em
   maiúscula só conta se vem depois do outro e o outro não termina em palavra
   toda em maiúsculas (créditos, títulos).

O começo do bloco e o fim do outro têm de aparecer uma vez só na janela; linhas
de tabela não entram (a ordem do pypdf nelas não é confiável).

Medido em 2026-11-28 nas conversões completas de `saida_livros/` (SWADE, Livro
de Regras, Compêndio) e na referência do Hell: 12 avisos, todos conferidos e
verdadeiros. Os casos são frases cortadas por um quadro ("Dificilmente há um
lugar" + "O EFEITO MORGANA" + "mais inóspito…", Livro de Regras PDF 9), por um
título no meio ("…ao adentrar" + "## MEDO" + "a tumba perdida", SWADE PDF 142)
e o "Pequenino". Antes dos ajustes, 7 falsos: fim de bloco repetido na página
("Patrulheiro Territorial"), bloco anterior curto ignorado ("Persuadir d12"),
créditos e linha de tabela; resolvidos pelas regras acima. Não pega o caso
"Pinças" (Livro de Regras PDF 180): lá o próprio pypdf lê o texto na mesma
ordem errada; só as coordenadas resolveriam (item 7 de `TODO.md`). Nem a
frase cortada por tabela (SWADE PDF 146), que as linhas de tabela ignoradas
fazem parecer em ordem.

### 5.26 Glossário oficial EN→PT (comando `glossary`, `pdf2md/glossary/`)

Monta **um glossário único** (`glossary/glossario.tsv`, fora do git) com as
traduções oficiais, a partir de pares de livros que existem nas duas línguas,
os dois já convertidos pelo pacote. Os pares ficam num JSON
(`glossary/pares.json`: `label`, e para `en` e `pt` o `md`, o `pdf` e o
`offset`; caminhos relativos ao JSON). Pares usados (2026-11-29): SWADE ↔
Edição Aventura (Revisada), Deadlands Rule book ↔ Livro de Regras, Companion ↔
Compêndio (as conversões EN estão em `saida_livros/en/`). Acrescentados em
2026-12-01, da edição anterior (Deadlands Reloaded ↔ Deadlands SW): Marshal's
Handbook ↔ Guia do Xerife e Player's Guide ↔ Guia do Pistoleiro (conversões PT
em `saida_livros/`, EN em `saida_livros/en/`).

**O arquivo** (`table.py`): colunas `en pt variants class gender status
confidence source note`, cabeçalho obrigatório em qualquer ordem, `#` comenta.
Status manuais, **nunca alterados** pelo extrator: `reviewed` (feito ou aprovado
à mão; é o padrão de linha sem status), `keep` (não traduzir; `pt` = `en`) e
`rejected` (par automático errado: não volta e o tradutor ignora). Status
automáticos, **regerados a cada execução** a partir de todos os pares: `official`,
`proposed` e `divergent` (opções separadas por ` | `; não vai ao modelo). Para
corrigir uma linha automática, edite-a e mude o status para `reviewed`. Se o
extrator achar outra tradução para uma linha manual, ela vai ao relatório.
`variants`: flexões `en=pt` separadas por `;` (`Marshals=Delegados`).

**Manutenção à mão.** O tradutor lê o TSV como estiver: editar não exige rodar
o extrator (só para acrescentar ou mudar pares de livros).

| Quero... | Faço |
|---|---|
| aprovar um `proposed` (ex.: Fighting = Lutar) | status → `reviewed` |
| corrigir uma linha automática | corrijo `pt` e status → `reviewed` (se ficar `official`, a próxima execução desfaz) |
| descartar um par errado | status → `rejected` (não apagar: apagada, a linha volta) |
| resolver um `divergent` | deixo só a opção certa em `pt`, status → `reviewed` |
| inserir um termo | linha nova com `en` e `pt` (sem status = `reviewed`) |
| não traduzir (nome próprio, "Buffalo Bill", "Law & Order Party") | linha com status `keep` (`pt` pode ficar vazio) |
| plural certo na tradução direta | `variants` (`Edges=Vantagens`); sem variante, o plural vai ao modelo |

Ordem sugerida de revisão: `proposed` das classes `stat` e `skill` (aparecem
em todo bloco de estatística), depois os `divergent` e os `[REVISAR]` de
`glossario.relatorio.txt`. Depois de editar, rode `translate` de novo: pelo
cache, só os segmentos que usam termos alterados voltam ao modelo. Erros no
arquivo (status desconhecido, `pt` vazio, confiança não numérica) param a
execução com o número da linha.

Critérios de revisão (combinados com o usuário em 2026-12-01): par errado →
procurar a tradução no texto do livro PT e corrigir (`reviewed`), senão
`rejected`; título genérico certo ("Using Miracles", "Background", "Monsters")
→ `rejected`, porque toda linha `reviewed` é imposta também no texto corrido;
nome próprio igual nas duas línguas → `keep`; conflito entre edições (Deadlands
SW/Reloaded × SWADE) → vale a linha `reviewed` da edição atual, e a antiga vai
para a `note` ("Deadlands SW: …"); na dúvida → fica `proposed` com
`[REVISAR]` na nota. Revisão feita: 177 linhas pendentes → 25 `proposed`
(todas com o motivo na nota); backup em `glossario.2026-12-01.antes-revisao.tsv`.

Cuidados: (1) rodar o extrator **regrava o arquivo** em ordem de classe e termo
e **perde as linhas de comentário `#`** (anotações: use a coluna `note`, que é
mantida); (2) edite num editor de texto (VS Code): o Excel costuma salvar em
outra codificação ou com outro separador e estraga acentos e colunas.

**Por que não pela posição**: as edições são de editoras e países diferentes
(conteúdo a mais, ordem diferente, revisões; o Compêndio difere bastante do
Companion), e cada uma ordena as listas fechadas (Vantagens, Complicações,
Poderes, Perícias) em ordem alfabética na sua língua. Medido no SWADE: alinhar os
marcadores por nível e posição dá 629 pares com capítulos certos, mas listas
erradas ("Hard of Hearing" ↔ "Guiado"). E os marcadores EN do Deadlands são
rasos (69 e 58, 2–3 níveis): os títulos vêm do **Markdown** convertido.

**Como funciona** (cada peso e limite é parâmetro de `services.glossary`):

1. **Seções** (`sources.py`): título, nível, página impressa e corpo de cada
   título do Markdown. "Requisitos:" que virou título volta ao corpo. Grafia
   (`recase`): o marcador de mesma página (±2) com o mesmo nome dá a grafia
   (aceita até 2 letras de ícone na frente: "Wvampiro Ancião", "D D Vampire";
   nunca parte de um título maior: "Dodge" não é "Improved Dodge"); título em
   maiúsculas sem marcador toma a grafia mais frequente no texto corrido.
2. **Casamento por conteúdo** (`content.py`), em qualquer ordem, dentro de uma
   janela de posição relativa (`max_drift` 0,12): âncoras do corpo (dados,
   modificadores, números, sem referências de página), linhas "Rótulo: valor",
   marca entre parênteses aprendida ("(Smarts)" = "(Astúcia)", depois de 2
   pares), composição ("Improved Dodge" contém "Dodge" → o par contém
   "Esquiva"; só evidência positiva), tamanho, cognatos. Aceita só o melhor da
   linha **e** da coluna com margem `content_min_margin` sobre o 2º, contando
   os candidatos já casados (nunca casar por eliminação: é assim que listas
   alfabéticas erram). No fim, cada par é reavaliado com o que foi aprendido.
3. **Lacunas** (`align.py`): a cadeia monotônica dos pares de conteúdo limita
   as lacunas; 1 título de cada lado = par por eliminação; mais = alinhamento
   por sequência dentro da lacuna. Os dois só geram `proposed`.
4. **Blocos de estatística** (`stats.py`): o vocabulário central (atributos,
   perícias, Pace/Parry/Toughness, estágios) não está em títulos. Em cada par
   casado por conteúdo, itens "Nome dado" e "Nome: número" com os mesmos valores
   **na mesma ordem** (3+ seguidos: atributos) votam por posição; o resto divide
   o voto entre os itens de mesmo valor (perícias, em ordem alfabética diferente);
   o 1º item dos requisitos vota por posição ("Novice" = "Novato"). Votação em
   rodadas: o que já foi decidido sai das seções. Nome que é junção de dois
   nomes/rótulos ("Novice Power Points", "Smarts Duration": linha sem
   separador) fica de fora.
5. **Termos** (`extract.py`): limpeza do título (marcas de lista, escapes,
   "3. ", letra de ícone "cDevil", "Capítulo Cinco:", " Chapter", artigo inicial
   dos dois lados: "The Agency" = "A Agência" → "Agency" = "Agência", porque o
   artigo se contrai em "da Agência"); título que não é termo vai ao relatório
   (frase, exemplo, mais de 8 palavras, PT em minúscula "de Liderança", PT
   terminado em preposição "O Fim da Guerra das"). `official` = casado por
   conteúdo com nota ≥ `official_score` e mesmo número (singular/plural) nos
   dois títulos ("Android" = "Androides" desce para `proposed`). Junção entre
   pares e livros: mesma tradução junta as fontes; uma `official` vence as
   `proposed` diferentes (vão à nota); sem `official`, vence a evidência
   estritamente mais forte (votos/conteúdo > eliminação > ordem); senão
   `divergent`.

**Medido** (2026-11-29, 3 pares, 981 termos: 438 `official`, 538 `proposed`, 5
`divergent`):

| Conjunto | Precisão | Observação |
|---|---|---|
| `official` do Deadlands (167, conferidos todos) | ~100% do par | erros eram de limpeza de título, corrigidos (números de passo, letra de ícone, sufixo "Chapter") |
| `official` do SWADE (~233, conferidos todos) | 232/233 | "Vampire" = "Urso": corpo trocado na própria conversão EN |
| `proposed` do Deadlands (amostra de 75) | 66/75 (88%) | erros concentrados em "par pela ordem"; a confiança não separa certos de errados |
| blocos de estatística | todos certos menos "Str" e "Self Duration" (`proposed`) | Agility, Smarts, Spirit, Strength, Vigor, Pace = Movimentação, Toughness = Resistência, Novice = Novato... `official` |

Por isso o tradutor usa só `official`, `reviewed` e `keep` (`proposed` só com
`--include-proposed`). Perícias como Fighting = Lutar, Notice = Perceber e
Shooting = Atirar saem certas, mas `proposed` (votos insuficientes): vale
revisá-las e marcar `reviewed`.

### 5.27 Tradução EN→PT (comando `translate`, `pdf2md/translate/`, `steps/translate/`)

`python -m pdf2md translate livro.md` grava `livro.pt.md` e
`livro.pt.relatorio.txt` (e, com `--side-by-side`, `livro.lado-a-lado.md`, com o
original citado acima de cada trecho traduzido). Opções: `--glossary`,
`--pages A-B` (páginas impressas; saída `livro.pA-B.pt.md`), `--model`,
`--include-proposed`, `--no-cache`. São passos comuns do pipeline (config
`translate`, motor `markdown`), então `--set passo.param=V` vale.

- **Segmentos** (`blocks.py`): o texto é cortado nas linhas em branco (os
  separadores ficam) e cada pedaço vira segmentos com prefixo e sufixo (`#`,
  `- `, `> `, `|`): a remontagem sem tradução é **idêntica byte a byte**
  (conferido nos 7 livros convertidos, 33.065 segmentos). Marcador de página,
  imagem e "2d6+1" sozinho não vão ao modelo.
- **Marcação** (`protect.py`): ênfase vira `<b>…</b>`/`<i>…</i>` (o modelo traduz
  dentro), link `<aN>texto</aN>`; imagem, código, wikilink e HTML viram `<xN/>`.
  Ida e volta idêntica nos 33.065 segmentos.
- **Termos** (`lookup.py`): só com a maiúscula do glossário ou em maiúsculas
  ("fear" numa frase não é o poder Fear); o mais longo primeiro; plural inglês
  e variantes. Termo de uma palavra no início de frase é só dica (a maiúscula
  não prova nada: "Quick thinking"). Divergentes não vão ao modelo (relatório).
- **Sem o modelo** (`direct.py`): segmento só de termos, números, dados,
  pontuação e conectivos (`and` → `e`) é traduzido por substituição ("Pace: 6;
  Parry: 4"). Dois termos colados só por espaço formam outra expressão ("Ghoul
  Burrow Complications" não é "Carniçal Cavar Contratempos") e vão ao modelo;
  plural sem variante também.
- **Modelo** (`model.py`, `translate_model`): lotes da mesma seção (até 300
  palavras, 20 itens) em lista JSON, com o título da seção, o trecho anterior já
  traduzido (contexto, não traduzir) e só os termos do lote; temperatura 0,
  semente 1 (parâmetros `translate_model.temperature` e `seed`, ex.:
  `--set translate_model.temperature=0.2`; outro modelo: `--model qwen:gen`).
  `reasoning_effort: "none"` é obrigatório no `gemma:gen` (gemma4 com
  "thinking"): sem ele o modelo gasta os tokens pensando e devolve vazio.
  Resposta que não é lista do mesmo tamanho = falha do lote (nunca adivinhada).
- **Verificações** (`checks.py`, parâmetros em `check_translation`): mesmas
  marcas; mesmos números, dados e modificadores ("século XVIII" = "18th
  century"); termos cobrados com a tradução do glossário (aceita flexão e
  artigo contraído); no máximo 2 palavras inglesas comuns; tamanho PT/EN entre
  0,8 e 1,7 (≥ 12 palavras); não voltar igual (exceto entrada de índice: só
  nomes e números, "Jesse James 180"). Falha → nova tentativa com o
  problema no prompt → falha de novo → **fica o original em inglês** e o
  relatório traz `[REVISAR]` com a tentativa. Ollama fora do ar num lote: o lote
  fica em inglês e a tradução continua.
- **Cache** (`cache.py`): `.cache_traducao/<livro>/<modelo>.jsonl`, chave =
  modelo, versão do prompt, texto protegido e termos do glossário do segmento.
  Só traduções aprovadas entram; uma execução interrompida retoma; mudar uma
  linha do glossário refaz só os segmentos que a usam.

**Medido** (2026-11-29):

- Razão de tamanho PT/EN nas edições oficiais (seções casadas por conteúdo):
  mediana 1,12; por parágrafo p5 0,77, p95 1,54 (1.334 pares); por seção p5
  1,01, p95 1,24 (487). Limites 0,8–1,7.
- Velocidade: ~9 s por lote de 300 palavras (`gemma:gen`).
- Avaliação (`ferramentas/avaliar_traducao.py`: chrF contra o texto oficial, só
  nas seções casadas por conteúdo; títulos fora, porque o glossário veio dos
  mesmos livros):

| Trecho | Modelo | chrF | Termos do glossário | Recusados |
|---|---|---|---|---|
| Deadlands pág. 39–46 (inglês sem traduzir: 31,1%) | `gemma:gen` | **78,3%** | 8/8 | 0 |
| | `qwen:gen` | 77,8% | 8/8 | 1 |
| | `gemma4:12b` | 77,6% | 8/8 | 0 |
| SWADE pág. 97–104 (inglês: 28,9%) | `gemma:gen` | **73,9%** | 44/44 | 2 |
| | `qwen:gen` | 72,2% | 44/44 | 6 |
| | `gemma4:12b` | 73,0% | 44/44 | 2 |

  Fica o `gemma:gen` (melhor nos dois trechos).
- **Hell on the High Plains inteiro** (`saida_livros/traducao/`, 110 mil
  palavras, 46 min): 3.777 segmentos, 205 sem o modelo, 2.401 ocorrências de
  termos do glossário, **39 recusados (1%)** e mantidos em inglês. Na 1ª
  execução eram 107; 58 eram entradas de índice que voltavam iguais (regra
  acima). Os restantes: nomes que voltam iguais sem número ("c Kentucky Pete"),
  nomes próprios que contêm um termo ("Buffalo Bill", "Law & Order Party",
  "Forest Fire" = "Incêndio Florestal") e 2 marcas `<b>` a mais. Reexecutar com
  o cache levou 74 s.

## 6. Livros de teste

PDFs em `exemplos_pdfs/` (fora do git).

| Livro | Offset | Marcadores | Trechos usados (PDF) | O que cobre |
|---|---|---|---|---|
| Savage Worlds - Edição Aventura (Revisada) | 2 | 793, 6 níveis | 21–24, 36–41 | tabelas de habilidades raciais (Construto = 8, Volumoso = −2), quadros, sombras de quadro |
| Deadlands - Livro de Regras (SWADE) | 2 | 524, 27 entre colchetes | 9–16 | 4 quadros (O Efeito Morgana, Caubóis e Zumbis, O "Sexo Frágil", Nativos Americanos), camadas de fundo, ilustração de página inteira |
| Deadlands - Compêndio (SWADE) | 2 | 230, 4 níveis | — (só `post`) | títulos |
| Deadlands - Hell on the High Plains | 2 | 79, 2 níveis | 9–16, 17–40 | marcadores rasos + fonte, soldado não detectado pelo Docling, cabeçalho de capítulo montado, página sem itens |
| Tormenta 20 - Jogo do Ano | 6 | nenhum | 18–28, 145–152, 286–294 | modo só-fonte, aberturas de capítulo, tabelas do Docling, falso quadro (Elfo) |
| Numenera - Descoberta | 1 | 1396, 6 níveis (Partes) | 22–30, 94–101, 222–230, 273–278 | Partes em `#`, criaturas com nível no título, tabelas, Lista de Cifras desalinhada |
| (Eng) SWADE | 1 | 735, 5 níveis | livro inteiro | par do glossário (§5.26); Docling com menos quebras de página que páginas (§9) |
| (Eng) Deadlands - Rule book (SWADE) | 2 | 69, 2 níveis | livro inteiro | par do glossário; marcadores rasos |
| (Eng) Deadlands - Companion (SWADE) | 2 | 58, 3 níveis | livro inteiro | par do glossário; conteúdo diferente do Compêndio |
| Deadlands SW - Guia do Xerife | 1 | nenhum | livro inteiro | par do glossário (Marshal's Handbook) |
| Deadlands SW - Guia do Pistoleiro | 1 | nenhum | livro inteiro | par do glossário (Player's Guide) |
| Deadlands Reloaded - Marshals Handbook | 3 | 111, 3 níveis | livro inteiro | par do glossário (Guia do Xerife) |
| Deadlands Reloaded - Players Guide | 5 | 140, 3 níveis | livro inteiro | par do glossário (Guia do Pistoleiro) |


## 7. Testes

Todos com `unittest` (sem dependências extras), na raiz do projeto. Precisam
dos PDFs em `exemplos_pdfs/` e das entradas/saídas de referência em
`tests/reference/` e `tests/golden/` — texto integral dos livros, fora do git.
Sem eles, os testes de regressão são pulados.

| Comando | Tempo | O que confere |
|---|---|---|
| `python -m unittest tests.test_config tests.test_pipeline tests.test_document tests.test_figure_text tests.test_missing_text tests.test_out_of_order tests.test_rules tests.test_cli_ollama tests.test_glossary tests.test_translate` | segundos | config, validação do pipeline, visões do Document, regras de texto sob figuras (§5.14–5.15, §5.23), avisos de texto ausente e fora de ordem (§5.24–5.25), travas de fidelidade (trava do PDF nas uniões, marca d'água fora do relatório, falsos títulos e rótulos), linha de comando e novas tentativas do Ollama, glossário (TSV, mescla, alinhamento, lista em outra ordem, votos de estatística, limpeza de títulos; §5.26) e tradutor (segmentos e marcação ida e volta, termos, tradução direta, verificações, tradução inteira com modelo falso e cache; §5.27). Só texto inventado: rodam num clone limpo |
| `python -m unittest tests.test_regression_post` | ~3 min | `post` nos 4 livros = `tests/golden/post/` (Markdown e relatório, byte a byte); passos desligados = `golden/options/` |
| `python -m unittest tests.test_regression_profile` | ~30 s | `profile` = `golden/profile/` |
| `python -m unittest tests.test_regression_fake_docling` | ~2 min | conversão inteira com o motor `docling` sobre um **Docling falso** (`tests/fake_docling.py`: documento montado com páginas, imagens e caixas reais do PDF; OCR e modelo falsos e determinísticos) = `golden/fake_docling/`. Roda todo o código de motor, figuras e quadros sem Docling nem Ollama. `PDF2MD_FAKE_CASE=0\|1\|2` roda um caso só. Na venv com o Docling real, cada caso roda num subprocesso que esconde o Docling |
| `python -m unittest discover -s tests -t .` | ~6 min | tudo |
| `python -m tests.excerpts [filtro] [--images ocr]` | minutos por trecho | **conversão real** (Docling + Ollama) dos trechos de teste, com o que observar em cada um; saída em `tests/runs/` |
| `python ferramentas/avaliar_traducao.py glossary/pares.json RÓTULO TRADUZIDO.pt.md A-B` | segundos (mais a tradução) | qualidade da tradução contra a edição oficial (§5.27): traduza antes o mesmo trecho com `translate --pages A-B` |

As referências de `tests/golden/` são as saídas do protótipo `converter_v2.py`
(o pacote é idêntico a ele). Depois de uma mudança **intencional** de
comportamento: rode o teste, confira a diferença (o `.relatorio.jsonl` diz qual
passo escreveu cada linha), regrave com `python -m tests.update_golden [post]
[profile] [fake N]` e registre o motivo em §9.

No ambiente Linux do agente (sem o Python do Windows, sem Docling, sem acesso
ao Ollama do usuário) rodam todos os testes acima menos `excerpts`: use `python3` no lugar do Python da venv.

Na venv do Windows (com o Docling real), o teste do Docling falso roda cada caso
num subprocesso (`fake_docling.run_package_isolated`) que põe
`sys.modules["docling_core"] = None` antes de importar qualquer coisa (o falso
escreve os links com `/` em qualquer sistema). Para medir a cobertura, o
subprocesso não conta: rode tudo num processo só com o Docling escondido desde
o início (`sys.modules["docling"]` = módulo com `_fake = True` e
`sys.modules["docling_core"] = None`) e
`python -m coverage run --source=pdf2md` (o `coverage` está na venv).

**Cobertura** (suíte inteira num processo, Docling escondido, 2026-11-29):
**84%** das linhas de `pdf2md/`. Abaixo de 75%:

| Arquivo | Cobertura | Por quê |
|---|---|---|
| `vision/ocr.py` | 0% | nos testes o OCR é sempre o falso |
| `steps/process/split_jumped_text.py` | 29% | os casos (Tormenta 20 PDF 25, Numenera PDF 24) não estão nos 3 livros do Docling falso (`TODO.md`, item 12) |
| `steps/output/move_boxes.py` | 55% | o modelo falso responde por paridade do tamanho do prompt |
| `engines/docling_export.py` | 62% | resgate de página vazia e caminhos de erro |
| `cli.py` | 71% | `convert` e `profile --save` |
| `steps/process/handle_figures.py` | 73% | ornamento de quadro, número de página desenhado, figura repetida |
| `config.py` | 73% | erros de `extends` |

Limites estruturais: as referências detectam mudança, não erro (são as saídas
do protótipo; um erro que já estava nelas passa); num clone limpo, sem os
arquivos fora do git, só rodam os unitários.

**Iterar rápido sobre conversões reais:** gere o ponto de retomada uma vez
(`--engine-set checkpoint_out=true`, de preferência com `--images ocr`) e rode os
passos de novo com `--engine-set checkpoint_in=ARQ.docling.json` (segundos a
poucos minutos; o OCR ainda roda). Os `.docling.json` dos trechos de teste ficaram
em `tests/runs/ckpt/` (fora do git).

## 8. Limitações conhecidas

- Imagens recuperadas direto do PDF ficam no fim do bloco da página, não na
  posição exata.
- Quadros que não começam pelo título não são detectados (ex.: "Criando
  Outras Perícias", Savage Worlds PDF 38) — custo aceito da regra conservadora.
- Quadros continuam no ponto em que o Docling os leu; só são movidos quando
  partem uma frase **e** o modelo confirma (§5.12). Quadro entre parágrafos
  completos fica onde está.
- Texto que contorna ilustrações pode sair fora de ordem (ex.: Pinças do
  Bando de Filhotes de Carrapato, Livro de Regras pág. 178; "Pequenino", SWADE
  pág. 17). Só avisado (§5.25); reordenar é o item 7 de `TODO.md`.
- Tabelas de várias colunas desmontadas pelo Docling (ex.: veículos, roupas e
  Favores do Livro de Regras) não são reconstruídas; só são avisadas (§5.19).
- Marcadores podem usar nomes diferentes dos títulos impressos (ex.: "Raça" ×
  "Ancestralidade"): esses títulos ficam com nível relativo e `[REVISAR]`.
- O modo só-fonte é aproximado (31–69% de concordância com os marcadores).
- Cabeçalhos corridos que mudam a cada capítulo ("CAPÍTULO UM", "CAPÍTULO
  DOIS" no Tormenta 20, ~12% das páginas cada) não atingem o limite de 35% e
  ficam no texto; idem nomes de capítulo repetidos no cabeçalho.
- O comando `post` não detecta quadros, não trata imagens e não move quadros (o
  motor `markdown` não tem o documento do Docling; ver o ponto de retomada, §3).
- Anotações do PDF (comentários de errata, ex.: "* Errata: Novato" no Compêndio)
  podem entrar no texto como parágrafos. Não tratado de propósito (ver §9).
- Colunas de margem com arte e referências (Numenera PDF 96) ficam salvas como
  imagem, além do texto recuperado (§5.15). Medido e mantido (§9).
- **Falha intermitente do Docling sem mensagem** (código de saída 127; Numenera
  PDF 22–30 e 273–278, Livro de Regras 19): com `python -X faulthandler` aparece
  `Windows fatal exception: code 0xc0000374` (corrupção de heap) dentro de
  `DocumentConverter.convert`, em threads nativas. A mesma página converte na
  tentativa seguinte. Não é do pacote. Se incomodar: `--engine-set
  num_threads=1`, ou atualizar docling/onnxruntime/torch.

## 9. Histórico de decisões

- **Exportar o documento inteiro** em vez de página por página: o original
  quebrava tabelas e repetia cabeçalhos na virada de página.
- **Na dúvida, manter a imagem**: o original descartava toda figura cuja
  descrição não tivesse "DESENHO"; como o Docling não descreve figuras com
  menos de 5% da página, ilustrações pequenas sumiam (sobrava só
  `<!-- image -->`).
- **Marcadores primeiro, fonte depois, relativo por último**: marcadores são a
  fonte mais confiável da hierarquia; a fonte cobre PDFs sem marcadores.
- **Quadros só marcados; movidos apenas com frase partida + SIM do modelo**
  (2026-11-28): mover texto tomado por quadro por engano bagunçaria a ordem de
  leitura sem chamar atenção, por isso o filtro sintático vem antes do modelo
  e qualquer resposta diferente de SIM mantém tudo no lugar.
- **Cabeçalho corrido = mesma altura em toda página**, não "na margem": nos
  livros de Deadlands/SWADE o cabeçalho é texto girado na lateral (altura
  ~0,72 da página), e o rótulo "REFERÊNCIA" do Numenera repete em 51% das
  páginas mas em alturas variadas (é conteúdo).
- **Marca d'água nunca repetida no relatório**: traz dados pessoais.
- **Anotações de errata do PDF não são tratadas** (2026-11-28): os comentários
  do Compêndio foram adicionados pelo próprio usuário e são um caso isolado.
  Não reabrir como pendência.
- **Tabelas desalinhadas só avisadas**: corrigir exigiria inventar valores.
- Pasta de imagens `<nome>_files` (padrão do Obsidian para notas com anexos), uma por arquivo
  de saída (antes, trechos diferentes sobrescreviam as imagens uns dos outros).
- **Protótipo → pacote** (2026-11-28): o `converter_v2.py` (um arquivo, 2.700
  linhas, estado global) virou o pacote `pdf2md/`, com cada passo isolado,
  habilitável e parametrizável por JSON, e o motor (Docling) trocável. Regra da
  migração: só paridade, nenhuma regra nova. Conferido: `post` idêntico byte a
  byte ao v2 nos 4 livros (e com as antigas `--sem-marcadores` /
  `--manter-repetidos`); conversão inteira idêntica com Docling falso (3 livros);
  `profile` e offset automático idênticos; com o Docling **real**, 5 trechos
  (Savage Worlds 36–41, Livro de Regras 9–16, Hell on the High Plains 9–16,
  Tormenta 20 18–28, Numenera 222–230) idênticos em Markdown, relatório e
  imagens no modo `--images ocr`, com o pacote 5–15% mais rápido. As saídas do v2 são as referências de
  `tests/golden/`. Código e parâmetros em inglês; mensagens e documentação em
  português.
- **Ordem do relatório** (migração): no v2, as linhas de quadros e de títulos
  sobre imagem iam para o fim do relatório; no pacote, cada linha sai na ordem
  em que o passo roda (e o `.relatorio.jsonl` diz qual passo a escreveu).
- **Bug da migração corrigido** (2026-11-28): `insert_missing_headings` falhava
  (`min()` de lista vazia) num Markdown sem marcadores de página; agora pula os
  títulos sem página.
- **Texto real sob figura nunca transcrito** (2026-11-28): antes, figura com
  metade ou mais das linhas já exportadas ia ao modelo, e a transcrição tomava o
  lugar das linhas que o Docling perdeu (Elfo, Tormenta 20 PDF 28: duas linhas e
  meia sumiram, `[REVISAR] possível alucinação` com 47%). Agora as linhas faltantes
  vêm do PDF e são reinseridas no parágrafo quando a lacuna é inequívoca (§5.15).
  Mudou as saídas do Docling falso (`tests/golden/fake_docling/`, regravadas):
  trechos reinseridos nos parágrafos, ordem das palavras corrigida, legendas
  separadas por coluna, texto já exportado não mais repetido abaixo da imagem.
- **Títulos sobre imagem** (2026-11-28): recusa de linha de tabela/referência
  terminada em número ("Montante 5 shins" escondia a ilustração da guerreira no
  Numenera PDF 97) e regra do título pela metade só contra títulos ("Armas",
  "Masmorras" no Tormenta 20 voltaram). No Tormenta 20 286–294, o novo título
  "Masmorras" acrescentou um tamanho de fonte ao modo só-fonte e alguns níveis
  mudaram (ex.: "Nome e ND" `###` → `####`; "Vários Inimigos" `##` → `###`): o
  modo só-fonte continua aproximado (§5.3).
- **Separação de blocos de colunas** (`split_jumped_text`, 2026-11-28): a
  pendência "colunas grudadas" atribuía o "Broktar Hellpipes… O povo mais
  numeroso" a `format_real_text`; a medição mostrou que o item já vinha assim do
  Docling. `format_real_text` também passou a abrir parágrafo ao mudar de coluna.
- **Números de página desenhados** (2026-11-28): no Numenera o número da página
  fica sobre um ornamento que o Docling trata como figura ("224", "276"). Só as
  figuras pequenas cujo único texto é o número são descartadas; colunas de margem
  com arte e referências (Numenera PDF 96) e o retrato com "27" (PDF 28) ficam.
  As espadas cinzentas do Numenera PDF 97 que pareciam "sombras" são a arte do
  livro (silhuetas), não camadas de sombra.
- **Relatório só com revisões por padrão** (2026-11-28, pedido do usuário): as
  alterações automáticas eram a maior parte do relatório e escondiam os
  `[REVISAR]`. `--report all` (ou `"report": {"level": "all"}`) devolve o
  relatório completo; o filtro só vale na gravação, então as referências de
  `tests/golden/` não mudaram.
- **"PARTE N:" juntado ao título** (2026-11-28, §5.2): só com ":" e só quando
  nada além de linhas em branco separa rótulo e título.
- **Aviso de texto do PDF ausente** (`warn_missing_text`, 2026-11-28, §5.24):
  primeiro só avisar, para medir quanto texto o Docling perde antes de tentar
  reinserir. O passo lê uma cópia das páginas: a 1ª versão pedia a visão
  `pages`, e a junção de volta mudava o Markdown (linha em branco entre
  marcadores de página vazios). Referências do `post` regravadas: só o relatório
  mudou, com 19 (SWADE), 4 (Livro de Regras), 4 (Compêndio) e 6 (Hell) avisos
  mais uma linha de resumo cada; Docling falso sem mudança. `update_golden`
  passou a gravar LF também no Windows.
- **Aviso de texto fora de ordem** (`warn_out_of_order`, 2026-11-28, §5.25):
  fase 1 do item de ordem de leitura (hoje item 7 de `TODO.md`), só avisar. Referências do `post`
  regravadas: só linhas novas no relatório (SWADE 1 aviso, Livro de Regras 5,
  Compêndio 1, Hell 2, mais o resumo).
- **Referência do `profile` do Hell regravada** (2026-11-28): as contagens de
  caracteres por fonte (bookantiqua 90799 → 90796, quatroslab 1028 → 1015)
  mudaram sem mudança de código. O protótipo `converter_v2.py`, rodado na venv,
  dá os números novos; a referência tinha sido gravada em outro ambiente
  (outra versão do pypdf). O Compêndio não mudou.
- **Aba lateral que é parte de um título partido** (2026-11-29, §5.17,
  `remove_side_tabs.keep_bookmark_parts`): nas conversões finais o Compêndio
  perdeu "CAMPOS DE CAÇA" (PDF 79). O Docling partiu o título do marcador
  "Regras dos Campos de Caça" em "REGRAS DOS" + "CAMPOS DE CAÇA", e a 2ª linha é
  igual à aba do capítulo. Agora um título também fica quando, somado à linha de
  título logo acima, está contido num marcador da página. Não basta estar
  contido: "SAVAGE WORLDS" (aba) está em muitos marcadores do SWADE, e a 1ª
  versão da regra mudou o Docling falso do SWADE PDF 36. Nenhuma referência
  mudou.
- **`warn_out_of_order` depois de `move_boxes`** (2026-11-29, §5.25): nas
  conversões finais, 4 avisos de texto fora de ordem eram frases que o
  `move_boxes` já tinha reunido (Livro de Regras PDF 9 e 19, Compêndio 21, The
  Abominable 148). O passo foi para a fase `output`, depois de `move_boxes`, e
  passou a ler os callouts (`> [!note] Título` conta como título). Referências do
  `post` regravadas: só a ordem das linhas do relatório mudou (os avisos agora
  vêm no fim); Markdown e conteúdo do relatório idênticos.
- **Relatório só com revisões mantém os detalhes** (2026-11-29, `report.py`):
  os casos de "N parágrafos partidos foram unidos:" e "N … NÃO foram unidos:"
  são linhas de alteração (`add`) logo depois do item `[REVISAR]`, e o filtro de
  2026-11-28 as descartava: o relatório dizia "6 … NÃO foram unidos:" sem dizer
  quais. Agora as linhas do mesmo passo logo após um item de revisão terminado
  em ":" vão junto; o cabeçalho conta só os itens de revisão. As referências não
  mudaram (comparam o relatório completo).
- **Cabeçalhos corridos por capítulo não removidos** (medido em 2026-11-28): no
  Tormenta 20 inteiro (407 págs., só pypdf), "Capítulo Um"…"Capítulo Nove" e os
  nomes de capítulo ficam todos na altura 0,03 (borda inferior), em sequências
  contínuas de páginas; o conteúdo parecido fica em outras alturas (abertura
  "Capítulo" 0,58; cabeçalho de tabela 0,88). A separação seria limpa, mas nos 3
  trechos do Tormenta 20 convertidos com o Docling nenhum desses rodapés aparece
  no Markdown: o Docling já os descarta. Reabrir só se aparecerem numa conversão
  completa do Tormenta 20 ou com outro motor; a regra seria: mesma linha (ou
  "capítulo + palavra") em 8+ páginas, sempre na faixa da borda (altura ≤ 0,06
  ou ≥ 0,94), em sequências de páginas, removida só nessas páginas.
- **Coluna de margem salva como imagem mantida** (medido em 2026-11-29, Numenera
  inteiro, `tests/runs/numenera_full/`, `--images ocr`): das 699 figuras do
  Docling, 59 são estreitas (< 30% da largura), altas (> 25% da altura) e coladas
  à borda; 33 contêm o número da página impressa e 12 têm o número e mais de 40
  caracteres de outro texto. A faixa da margem traz sempre a arte decorativa, e
  várias trazem também uma ilustração de verdade no mesmo recorte (PDF 174
  `ilustracao_181`, PDF 354 `ilustracao_357`, PDF 28 `ilustracao_037`):
  descartar perderia arte. O texto já é recuperado pelo §5.15 com `[REVISAR]
  texto do PDF engolido por figura`. Se um dia valer, recortar a faixa de texto
  da imagem em vez de descartá-la.
- **Correções manuais nas saídas de 2026-11-29** (`saida_livros/2026-11-29/`,
  fora do git): depois das conversões finais, o agente corrigiu à mão, sempre
  conferindo no texto pypdf, títulos partidos (Compêndio PDF 79), legendas de
  mapa em callout recolhido "Texto do mapa" (Compêndio PDF 111, The Abominable
  PDF 128), trechos ausentes reinseridos (Livro de Regras PDF 94, Hell PDF 61,
  The Abominable PDF 105), tabelas de veículos e equipamentos reconstruídas
  (Livro de Regras PDF 38, 40–41, 44–45; SWADE PDF 83, 98–99), `&amp;` → `&`,
  74 hífens de palavras compostas restaurados e 109 frases e itens partidos
  unidos. A lista completa e o que ficou pendente estão em
  `saida_livros/2026-11-29/PENDENTES.md`. **Uma reconversão desfaz essas
  correções.** As regras que elas sugerem estão em `TODO.md` (itens 3, 5 e 6).
- **Exportação página por página quando as quebras não batem** (2026-11-29,
  `docling_export`, parâmetro `per_page_on_mismatch` do motor): no SWADE em
  inglês o Docling gerou 201 quebras de página para 210 páginas (páginas sem
  itens não geram quebra), e o código só avisava: os marcadores `📄 Pág.` saíram
  2 páginas atrasados, o `insert_missing_headings` pôs títulos dos marcadores
  sobre o corpo de outras Vantagens ("Free Runner" sobre Steady Hands) e o
  relatório teve 1.296 itens. Agora, só nesse caso, cada página é exportada à
  parte (`export_to_markdown(page_no=n)`): 120 itens. Custo aceito: nesse caso
  raro uma tabela que atravessa a página pode partir (o motivo do 1º item deste
  histórico). Quando as quebras batem nada muda: referências idênticas
  (`post`, Docling falso).
- **Glossário único, em TSV, regerado a cada execução** (2026-11-29, decisão do
  usuário; §5.26): um arquivo só, fácil de editar à mão (muitas vezes feito do
  zero). As linhas automáticas são regeradas para que um par errado de uma
  execução antiga não fique para sempre; as manuais (`reviewed`, `keep`,
  `rejected`) nunca mudam. Linguagem inclusiva: sem regra própria, segue o
  glossário (no SWADE PT, "Mestre" 288 vezes, "quem mestra" 3).
- **Casar por conteúdo antes da ordem** (2026-11-29, §5.26): a 1ª versão alinhava
  por sequência e casava as listas por árvore de títulos; os níveis dos títulos
  EN eram irregulares e as listas alfabéticas casavam errado. A 2ª casa por
  conteúdo em qualquer ordem e usa a ordem só nas lacunas. A margem passou a
  contar os candidatos já casados (casar por eliminação errava "Free Runner" =
  "Mãos Firmes") e a composição ficou só positiva ("Queda" = Falling dentro de
  "Duro na Queda" desfazia "Tough as Nails").
- **Tradutor: falha fica em inglês** (2026-11-29, decisão do usuário; §5.27):
  na dúvida, nenhuma regra errada em português; a tentativa vai ao relatório.
  Linhas só de termos e números saem sem o modelo (decisão do usuário). Modelo
  escolhido pela avaliação: `gemma:gen`.
