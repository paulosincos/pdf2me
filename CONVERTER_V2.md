# converter_v2.py — guia de manutenção

Converte livros de RPG em PDF para Markdown (Obsidian) com o Docling e corrige,
num pós-processamento, os problemas que a conversão do `converter.py` original
deixava. Este documento descreve **o que o script faz, por que cada regra
existe, onde ela está no código e como testar** depois de qualquer mudança.

Pendências e ideias para o futuro: [PENDENCIAS.md](PENDENCIAS.md).

---

## 1. Instalação

```shell
py install 3.12
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install docling pypdf rapidocr onnxruntime
```

- **rapidocr + onnxruntime** (opcionais): OCR de títulos desenhados como imagem (§4.14).

- **Docling**: conversão do PDF (layout, texto, tabelas, figuras). Testado com
  docling 2.150.1 / docling-core 2.107.0.
- **pypdf**: marcadores (bookmarks), texto com fonte e posição, imagens
  embutidas e suas posições. Usa Pillow (já vem com o Docling).
- **Ollama** local em `http://localhost:11434` com um modelo de visão
  (padrão `gemma:gen`). O Ollama roda com paralelismo 1: as imagens são
  enviadas uma por vez, o que custa tempo mas não causa erro.

O script verifica no início se o modelo existe no Ollama e para com a lista
dos modelos disponíveis se não existir (sem isso, todas as descrições voltam
vazias e as imagens se perdem em silêncio).

## 2. Uso

```shell
# conversão completa
.\venv\Scripts\python.exe converter_v2.py "livro.pdf" [pasta_saida] OFFSET

# teste rápido num trecho (páginas do PDF)
.\venv\Scripts\python.exe converter_v2.py "livro.pdf" [pasta_saida] OFFSET --paginas=30-45

# só o pós-processamento sobre um Markdown já convertido (não usa Docling nem Ollama)
.\venv\Scripts\python.exe converter_v2.py --so-pos "livro.md" "livro.pdf" OFFSET

# perfil do PDF (segundos, só pypdf): marcadores, offset, fontes, imagens, repetições
.\venv\Scripts\python.exe converter_v2.py --perfil "livro.pdf" [--salvar [pasta]]

# offset descoberto sozinho
.\venv\Scripts\python.exe converter_v2.py "livro.pdf" [pasta_saida] auto
```

| Opção | Efeito |
|---|---|
| `OFFSET` | (página do PDF) − (página impressa). Ex.: pág. 1 do livro = pág. 3 do PDF → 2 |
| `--paginas=A-B` | converte só as páginas A a B do PDF; saída `<nome>.pA-B.md` e imagens em `<nome>.pA-B_files` |
| `--modelo=NOME` | modelo de visão do Ollama (padrão `gemma:gen`) |
| `--sem-marcadores` | ignora os marcadores do PDF e usa só o tamanho da fonte (útil para testar o modo de PDFs sem marcadores) |
| `--limiar-fonte=3.5%` | fração mínima de títulos para um tamanho de fonte ganhar nível próprio (ver §4.3) |
| `--so-pos` | grava `<nome>.pos.md`, sem alterar o original. **Não** detecta quadros nem trata imagens (isso precisa do documento do Docling) |
| `auto` / `--offset=auto` | no lugar do OFFSET: estima pelo número impresso nas páginas (§4.9). Também vale com `--so-pos` |
| `--perfil` | não converte; imprime o levantamento do PDF (§4.11). `--salvar [pasta]` grava `<nome>.perfil.txt` |
| `--manter-repetidos` | não remove marcas d'água nem cabeçalhos corridos (§4.10) |
| `--sem-mover-quadros` | não consulta o modelo para mover quadros que partem frases (§4.12) |
| `--config=arquivo.json` | substitui limites numéricos do script, ex. `{"MIN_CARACTERES_QUADRO": 200}`. Só aceita constantes numéricas existentes em MAIÚSCULAS; nome errado = erro |

Saídas:

- `<nome>.md` — o Markdown, com marcadores `` `📄 Pág. X` `` (página impressa).
- `<nome>_files/` — ilustrações (`ilustracao_NNN.png`, `pagina_NNN.png`).
- `<nome>.relatorio.txt` — tudo o que o pós-processamento alterou. Linhas com
  `[REVISAR]` são decisões incertas que valem conferência no PDF.

Offset: use `auto` ou rode `--perfil` antes (mostra o offset estimado e as
páginas divergentes). À mão: abrir páginas espalhadas do PDF, achar o número
impresso e calcular a diferença.

## 3. Fluxo (ordem das etapas)

`main()` → `converter_pdf()` → `pos_processar()` → `aplicar_callouts()` →
`mover_quadros()` (só na conversão) → grava.

**Em `converter_pdf()`** (precisa do Docling):

1. Converte o PDF com Docling: tabelas no modo `TableFormerMode.ACCURATE`,
   descrição de imagens pelo Ollama com `picture_area_threshold=MIN_AREA_PAGINA`.
2. `imagens_embutidas()` — lê do PDF as imagens embutidas, com posição, e
   descarta fundos/ornamentos (§4.5).
3. `tratar_ilustracoes()` — decide para cada figura do Docling: salvar a
   imagem, usar a transcrição ou ignorar (§4.4).
4. `marcar_quadros()` — marca o texto de quadros flutuantes com `⟦Qn⟧` no fim
   do texto de cada item (§4.6).
5. Exporta o documento **inteiro** de uma vez (`page_break_placeholder`), para
   não quebrar tabelas/parágrafos entre páginas; associa cada bloco à sua
   página usando só as páginas que têm itens (página sem item = bloco vazio).
6. Acrescenta, no fim do bloco de cada página, as imagens embutidas que o
   Docling não detectou (§4.5); resgata pelo modelo de visão páginas quase
   vazias (menos de 40 caracteres e nenhuma imagem).

**Em `pos_processar()`** (também roda com `--so-pos`):

0. `limpar_caracteres()` — pontilhados de índice e ícones de fontes especiais
   (§4.16).
1. `ler_marcadores()` + `Fontes` — marcadores e tamanhos de fonte.
   Logo depois, `remover_repetidos(detectar_repetidos())` — marcas d'água e
   cabeçalhos corridos (§4.10) — e `remover_laterais(detectar_laterais())` —
   abas de capítulo giradas na borda (§4.17), antes dos títulos porque a marca
   d'água pode vir grudada num título.
2. `corrigir_titulos()` — nível de cada título (§4.1–4.3).
3. `inserir_titulos_ausentes()` — títulos dos marcadores que o Docling perdeu.
4. `reconstruir_tabelas()` — tabelas de rolagem que viraram listas (§4.7).
5. `avisar_tabelas_suspeitas()` e `avisar_tabelas_nao_reconhecidas()` — só
   avisam (§4.7, §4.19).
6. `juntar_paginas()`, `tirar_marcadores_de_tabelas()`,
   `linhas_de_secao_em_tabelas()`, `juntar_hifenizacao()`.
7. `unir_paragrafos()` — parágrafos partidos por quebra de página/coluna (§4.18).

**Por último**, `aplicar_callouts()` transforma os blocos marcados `⟦Qn⟧` em
callouts `> [!note] Título`. Tem de ser **depois** do pós-processamento: ele
ignora linhas que começam com `>`, e os títulos/tabelas de dentro dos quadros
precisam ser corrigidos antes. Depois dele, `mover_quadros()` (§4.12), que
precisa dos callouts já montados.

## 4. Regras e limites

Todos os valores abaixo foram medidos em imagens/páginas reais dos livros de
teste (§5). Ao mudar um limite, rode a regressão (§6).

### 4.1 Títulos pelos marcadores do PDF (`corrigir_titulos`, `ler_marcadores`, `parecido`)

- Nível = profundidade do marcador − nível base + 1. **Nível base**: a
  profundidade mais rasa com pelo menos 3 marcadores (ignora "Capa", nome do
  arquivo etc. no topo da árvore). No Numenera isso põe as Partes em `#`.
- Comparação título × marcador (`parecido`): ignora acentos/pontuação e a
  marca `⟦Qn⟧`; ignora números finais ("ABYKOS 4 (12)" = "Abykos"); aceita
  prefixo se o menor tiver ≥ 60% do maior ("Androide" × "Androides" sim,
  "Golden" × "Golden City Brewery" não); aceita sufixo ("de Liderança" ×
  "Vantagens de Liderança"); senão, similaridade ≥ 0,88.
- Marcadores `[entre colchetes]` = quadros laterais (só o Livro de Regras de
  Deadlands usa).
- Título repetido no topo da página seguinte (cabeçalho de continuação) é
  removido.

### 4.2 Falsos títulos e rótulos (`eh_falso_titulo`, `eh_rotulo`)

Viram **texto comum**: cabeçalhos de tabela (`CHAVES_TABELA`: "d20 Efeito",
"Carta Resultado", "Valor", "Pen."...), preços (`$400`), linhas só de números,
linhas de perfil ("Movimentação:", "Atributos:"), linhas de atributos com 3+
pares "Abrev número" ("For 5, Des 4, Con 1..."), códigos curtos ("ND 1/4").
Exceção: "Bônus **De** Cobertura" é título real.

Viram **negrito**: rótulos terminados em ":" com até 4 palavras
("Habilidades Especiais:") e rótulos com valor numérico/código curto
("Nível de Medo: 4", "FEAR LEVEL: 2"). "Tabela 1-2: Raças" **não** é rótulo.

### 4.3 Títulos pelo tamanho da fonte (classe `Fontes`)

Usado para títulos que não estão nos marcadores, e para tudo quando o PDF não
tem marcadores.

- Tamanho de cada título = tamanho efetivo da fonte no trecho do PDF com o
  mesmo texto (pypdf `visitor_text`, mesma página ±1).
- Com marcadores: calibra tamanho → nível pelos títulos que estão nos
  marcadores (votação).
- Sem marcadores: ranking só dos tamanhos dos **títulos** detectados pelo
  Docling (não de todo o texto: com todo o texto, capitulares e números de
  página geravam 20 "níveis" e a concordância caía a 1%). Tamanhos próximos
  (< 4%) são agrupados; só grupos com ≥ `LIMIAR_FONTE` (3,5%) dos títulos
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

### 4.4 Figuras detectadas pelo Docling (`tratar_ilustracoes`, `eh_transcricao_valida`)

Prompt de triagem (`PROMPT_TRIAGEM`): o modelo transcreve o texto da imagem
ou responde DESENHO; pede para ignorar palavras cortadas nas bordas.

| Situação | Resultado |
|---|---|
| Menor que `MIN_LADO_PX` (48 px) ou `MIN_AREA_PAGINA` (0,3% da página) | ignorada (ornamento) |
| Docling não descreveu (antes: limiar padrão de 5% da página) | reenvia ao Ollama |
| DESENHO, vazia, < `MIN_TEXTO_TRANSCRICAO` (30 caract.) ou só fragmentos | **salva a imagem** (na dúvida, mantém) |
| Transcrição de verdade | entra o texto no lugar exato da imagem |

- "Só fragmentos": < 5 palavras, ou > 50% de palavras com ≤ 3 letras, ou
  linhas com média < 12 caracteres (ex.: "ing, but, m a, ave...": pontas do
  texto que contorna a ilustração).
- Mesma imagem em ≥ `REPETICOES_ORNAMENTO` (4) figuras → um arquivo só.
- **Troca pela original do PDF** (`casar_embutida`): se uma imagem embutida na
  mesma página tem proporção parecida (±12%) **e** semelhança visual ≥
  `SEMELHANCA_MINIMA` (0,45; correlação de miniaturas 24×24 em cinza), salva a
  original (limpa, com transparência) no lugar do recorte. Medido: soldado
  recorte × original = 0,64; cabeçalho de capítulo × uma peça dele = −0,23.
- A descrição do Docling é limpa da figura (senão "DESENHO" aparece solto na
  saída); exporta com `include_annotations=False`.

### 4.5 Imagens embutidas no PDF (`imagens_embutidas`)

Servem para trocar recortes pela original (§4.4) e para recuperar ilustrações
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

### 4.6 Quadros flutuantes (`marcar_quadros`, `aplicar_callouts`)

Conservador: errar para menos não piora nada; errar para mais embrulha texto
principal num callout. O texto **não é movido**.

Um grupo de itens de texto vira quadro se:

- está **inteiro** dentro de uma imagem de fundo (nem minúscula, nem da página
  toda); com imagens sobrepostas (sombra + papel), vale a **maior**; **e**
- tem ≥ `MIN_CARACTERES_QUADRO` (150) caracteres (exclui faixas de título); **e**
- o **primeiro** item é um título curto, em família de fonte diferente da do
  corpo (Astango, RiversideTexture...) ou marcado como título pelo Docling; **e**
- os itens são **contínuos** na ordem de leitura (sem texto principal no
  meio — isso eliminou o falso positivo da ilustração de fundo da página do
  Elfo, no Tormenta 20);
- **ou** contém o título de um marcador `[entre colchetes]`.

Aprendizado: o **corpo** dos quadros usa a mesma fonte do texto principal
(Book Antiqua no Deadlands, Palatino no Savage Worlds); só o título difere.

A marca `⟦Qn⟧` vai no **fim** do texto do item (no início atrapalharia a
detecção de títulos e tabelas); `normalizar`, `eh_rotulo`, `eh_falso_titulo` e
`parecido` a ignoram; `aplicar_callouts` e o relatório a removem.

### 4.7 Tabelas

- `reconstruir_tabelas`: cabeçalho curto ("d20 Efeito", ou "Valor" +
  "Habilidade" em duas linhas) + itens `- N texto` → tabela de 2 colunas.
  Trata: título real entre as duas metades do cabeçalho (fica acima), linhas
  de continuação (minúscula), valor deslocado ("- 11" sozinho + texto no
  parágrafo seguinte; valor solto no fim, como o 12 da Tabela de Lesões),
  sub-rolagens "Role 1d6:" na mesma célula com `<br>`, cartas de baralho
  (Dois…Ás, Curingas). Sempre `[REVISAR]`.
- `linhas_de_secao_em_tabelas`: linha com o mesmo texto em todas as células
  (célula mesclada no PDF, "Corpo a Corpo - Leves") → negrito na 1ª célula.
- `avisar_tabelas_suspeitas`: **só avisa** — coluna numérica com muitas
  células vazias, ou dois números numa célula ("49 50"). Não corrige porque
  seria preciso inventar valores (ex.: Lista de Cifras do Numenera, sem os
  números 1–20).
- Marcadores de página que caem dentro de uma tabela vão para depois dela.

### 4.8 Hifenização (`juntar_hifenizacao`)

"deser-" + "tam" entre parágrafos/itens, e "bra- vamente" dentro da linha.

### 4.9 Offset automático (`estimar_offset`, `_amostra_de_paginas`)

- Amostra de ~37 páginas entre 5% e 95% do PDF. Em cada uma, as linhas do
  `extract_text` que são só um número de 1 a 3 dígitos votam em
  `página do PDF − número` (só diferenças de 0 a 59).
- Offset = diferença mais votada. "Divergente" = página com número em que
  nenhum candidato bate com o offset escolhido; listada no perfil e como aviso.
- Medido (2026-11-28): Compêndio 2 (37/37), Hell on the High Plains 2 (36/36),
  Livro de Regras 2 (34/34), Savage Worlds 2 (36/36, estável), Numenera 1
  (37/37), Tormenta 20 6 (35/36; PDF 20 divergente — página de abertura).
- Sem números encontrados: `auto` aborta e pede o offset à mão.

### 4.10 Marcas d'água e cabeçalhos corridos (`detectar_repetidos`, `remover_repetidos`)

Detecção no PDF (amostra de até 60 páginas; PDFs com menos de 10 páginas não
são analisados), por linha de texto agrupada pela altura (`_linhas_com_posicao`),
de 4 a 80 caracteres, números trocados por `#`:

| Tipo | Critério | Remoção no Markdown |
|---|---|---|
| marca d'água | em ≥ `MARCA_DAGUA_MIN` (80%) das páginas | de qualquer ponto da linha (espaços flexíveis, sem diferenciar maiúsculas); linha que sobra vazia (ou só `##`) sai |
| cabeçalho corrido | em ≥ `CABECALHO_MIN` (35%) das páginas **e** ≥80% das ocorrências na mesma altura da página (tolerância `ALTURA_CABECALHO` = 2%) | só a linha inteira; **nunca** um título, nem linha seguida de título (abertura "CAPÍTULO 3" + "# Magia"); título igual é mantido e vira `[REVISAR]` |

- Nunca entram: números puros, textos com dado (`d6`), com `: N` ou terminados
  em `:` (perfis, "Habilidades Especiais:").
- Medido: cabeçalhos corridos 41–62% das páginas (Deadlands, Savage Worlds,
  na lateral girada — por isso o critério é altura constante, não margem);
  marca d'água do Tormenta 20 100%; perfis de criatura até 22%; rótulo
  "REFERÊNCIA" do Numenera 51%, mas em alturas variadas → **não** removido.
- Relatório: `[REVISAR]` com o texto e quantas vezes saiu; para marca d'água o
  texto **não** é repetido (traz nome/e-mail do comprador), só o tamanho.
  `_mascarar` troca e-mails por `<e-mail>` em qualquer texto mostrado.
- Efeito na regressão: Hell on the High Plains +1 ("DEADLANDS: THE WEIRD WEST").

### 4.11 Modo perfil (`perfil`)

Só pypdf, segundos (Numenera, 417 págs.: ~18 s). Mostra: páginas e tamanho;
marcadores por nível, quantos entre colchetes e amostra da árvore; offset
estimado e divergências; fonte do corpo, famílias e tamanhos maiores que o
corpo (candidatos a título); imagens por página, fundos de página inteira e
páginas quase sem texto (amostra de 30); textos repetidos que serão removidos;
comando sugerido e trechos para teste rápido (inclui um com quadro, se houver
marcador entre colchetes).

### 4.12 Quadros que partem frases (`candidatos_a_mover`, `mover_quadros`)

- Candidato: parágrafo A (texto corrido) **sem** pontuação final, seguido de um
  ou mais callouts (e marcadores de página) e de um parágrafo B que começa com
  minúscula.
- Para cada candidato, pergunta ao modelo (`PROMPT_CONTINUIDADE`, via
  `consultar_ollama_texto`) se B continua a frase de A. Só `SIM` move: une A+B
  (sem espaço se A termina em hífen) e põe o(s) callout(s) logo depois.
  Resposta vazia, `NÃO` ou outra coisa: não mexe. Tudo vai ao relatório.
- Limite `MAX_CONSULTAS_QUADROS` = 40 por conversão. Erro nesta etapa não
  derruba a conversão (só avisa).
- `max_tokens` = 400: com 10, o gemma:gen devolvia resposta vazia.
- Medido com gemma:gen: frase claramente partida → SIM; casos ambíguos → vazio
  (não move). O marcador de página que estava entre o quadro e B fica depois
  do quadro (o texto de B pode ficar antes do marcador da sua página).

### 4.13 Novas tentativas no Ollama (`_chamar_ollama`)

`TENTATIVAS_OLLAMA` = 3, com espera de 5 s e 15 s. Vale para imagens
(`consultar_ollama_imagem`) e texto. A descrição de imagens feita **pelo
Docling** (`PictureDescriptionApiOptions`) não passa por aqui.

### 4.14 Títulos sobre imagem (`detectar_faixas`, `_texto_pdf_na_figura`, `texto_de_faixa`)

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
   - o Docling ainda não o exportou.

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
   a altura (`PROPORCAO_MIN_FAIXA`). O texto lido não pode começar com minúscula nem
   ter hífen. Motivo: no Livro de Regras, placas de cidade ("WELCOME TO DODGE",
   proporção 2:1) e logotipos quadrados das ferrovias se repetiam 3 a 5 vezes e
   viravam título.

A figura é trocada pelo título. O nível vem do marcador quando ele existe. Sem
marcador, o nível sai do tamanho da faixa: 10% ou mais da página dá `#`, menos
dá `##`. Depois, `corrigir_titulos` ainda ajusta o nível. Cada título encontrado
fica registrado no relatório. Se o rapidocr ou o onnxruntime não estiverem
instalados, só o OCR fica desligado; a leitura do texto real continua funcionando.

### 4.15 Leitura das figuras: `--imagens=auto|ocr|modelo` (`ler_imagem`)

Cada figura passa por esta ordem:

1. **Faixa de título** (§4.14): vira título.
2. **Texto real do PDF engolido pela figura** (40 letras ou mais dentro da caixa,
   ainda não exportado pelo Docling): sai o texto do PDF, nunca uma transcrição. Pode
   ser um parágrafo ou um balão de fala. A arte é mantida como imagem e o texto vem
   logo abaixo dela. Os parágrafos são separados pela pontuação final mais o recuo,
   pelo salto vertical ou por uma linha curta em maiúsculas (que vira `##`). As
   linhas que o Docling já tinha exportado ficam de fora. Cada caso vai para o
   relatório como `[REVISAR]`.
   - Motivo: no SWADE (pág. 11), o modelo "transcreveu" um parágrafo que o Docling
     tinha engolido. O PDF diz "concede" e "$500"; a saída trazia "fornece" e
     "100 moedas".
3. **Imagem sem texto real**, conforme `--imagens`:
   - `auto` (padrão): o OCR faz a triagem. Com menos de 40 letras legíveis, a figura
     é desenho e o modelo não é consultado. Com mais, o modelo transcreve e o OCR
     confere a transcrição: se menos de 50% das palavras do OCR aparecem nela, o
     caso vai para o relatório como `[REVISAR] possível alucinação`.
   - `ocr`: o modelo nunca é usado, nem em `mover_quadros`. Uma imagem com texto é
     transcrita pelo OCR e marcada para revisão. O OCR erra acentos e fontes
     estilizadas.
   - `modelo`: o comportamento antigo. O Docling manda todas as figuras ao modelo.

A descrição de figuras pelo Docling (`do_picture_description`) só fica ligada no
modo `modelo`.

Medição no SWADE, páginas 8 a 50 do PDF:

| Modo | Tempo | Consultas ao modelo |
|---|---|---|
| `modelo` | 330 s | todas as 17 figuras |
| `auto` | 154 a 175 s | 5 |
| `ocr` | 94 s | nenhuma |

### 4.16 Caracteres estranhos (`limpar_caracteres`)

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

### 4.17 Abas laterais giradas (`detectar_laterais`, `remover_laterais`)

As abas de capítulo na borda da página ("CAPÍTULO 1" no SWADE, "TERRA DE NINGUÉM"
no Livro de Regras, "RELÍQUIAS" no Compêndio) são texto **girado 90°** no PDF
(matriz de texto com `a = 0` e `b ≠ 0`). Mudam a cada capítulo, então não atingem
o limite de 35% dos cabeçalhos corridos (§4.10).

- Aba = texto girado, de 3 a 60 caracteres, presente em **3 ou mais páginas**
  (`MIN_PAGINAS_LATERAL`). Medido: só as abas passam; textos girados de créditos
  ("RETROPUNK PUBLICAÇÕES") aparecem em 1–2 páginas.
- Remove só a **linha inteira** igual à aba **daquela página** (também como título
  ou em negrito).
- Um título só sai se **não** houver marcador do PDF com o mesmo texto naquela
  página (abertura de capítulo).
- Cada remoção vai para o relatório.

### 4.18 Parágrafos partidos (`unir_paragrafos`)

Junta A + B quando:

- A é parágrafo comum (sem título, lista, tabela, quadro, imagem, marcador) **ou
  uma lista** cujo último item ficou aberto ("- AGWÉ: … Aqueles que são
  conduzidos" + "por Agwé são…"), com 30+ caracteres na última linha;
- A termina sem pontuação final (letra, número ou vírgula);
- B é parágrafo comum e começa com **minúscula**;
- entre os dois só há linhas em branco ou marcadores de página;
- os dois estão no mesmo quadro (`⟦Qn⟧`), ou ambos fora de quadro;
- **trava do PDF** (`_vizinhos_no_pdf`): os últimos 20 caracteres de A (compactos)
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

### 4.19 Aviso de tabela não reconhecida (`avisar_tabelas_nao_reconhecidas`)

Não altera nada. Avisa por página quando há:

- uma linha (sem `#`, `-`, `*` ou `:`) de 2 a 10 palavras com 2+ nomes de coluna
  conhecidos (`COLUNAS_TABELA`: custo, peso, tamanho, manob, vel, resistência…),
  pelo menos 40% das palavras; ou
- 3+ valores soltos em linhas próprias ("2", "$400", "- 19 km/h", "11 (2)").

Pega os casos que o usuário apontou no Livro de Regras: veículos (pág. 36), roupas
(38), Favores (62). Falso positivo conhecido: índice remissivo (Compêndio PDF 117).

### 4.20 Ornamentos de quadro (`_ornamento_de_quadro`) e título partido do quadro

- Os arabescos dos cantos dos quadros (ex.: "O Efeito Morgana") passavam pelo
  filtro de ornamento (48 px) e entravam no meio do callout, quebrando-o.
- Agora é descartada a figura com:
  - lado maior até 100 px (`MAX_LADO_ORNAMENTO_QUADRO`; medido: cantos 80–90 px,
    logotipos e código de barras dos créditos 110–115 px);
  - centro dentro (folga de 15 pt) de uma caixa de fundo de quadro do PDF
    (`_caixas_de_fundo`);
  - até 2 letras legíveis pelo OCR (`MAX_LETRAS_ORNAMENTO`).
- Sem caixa de fundo ou sem OCR, não decide (mantém a imagem).
- Teste: Livro de Regras PDF 8–12 → 4 ornamentos de quadro descartados, quadro
  inteiro.
- `aplicar_callouts` junta título partido em dois no começo do quadro ("## O
  EFEITO" + "## MORGANA" → `> [!note] O EFEITO MORGANA`) quando as duas partes
  estão em maiúsculas e têm até 40 caracteres.

### 4.21 Itens de lista partidos (`unir_itens_partidos`)

- O Docling às vezes parte um item de lista em dois "- " ("- Armadura +4: A
  barata tem uma" + "- concha dura.").
- Une ao anterior o item que começa em **minúscula**, quando o anterior tem
  15+ caracteres (`MIN_CARACTERES_ITEM`) e termina em letra, dígito ou vírgula,
  com o mesmo prefixo (`- ` ou `> - `) e fora de marca de quadro.
- Item seguinte em maiúscula **não** é unido: "Aumentar um Atributo…, ou" +
  "Escolher uma Vantagem" são opções diferentes (medido nas saídas completas).
  Casos como "- Destemido: Imune a Medo e" + "- Intimidar." ficam partidos.
- Mesma trava do PDF de §4.18; uniões e recusas vão para o relatório. Roda antes
  de `unir_paragrafos`.
- Medido na regressão: 56 uniões, nenhuma errada; 2 recusadas.

### 4.22 Título sobre imagem pela metade

- Se a caixa da figura cobre só a 1ª linha de um título que o Docling já exportou
  na página ("ARQUÉTIPOS DO" de "ARQUÉTIPOS DO VELHO OESTE", Livro de Regras
  PDF 19), o pedaço não vira título (`detectar_faixas`).

## 5. Livros de teste

PDFs na pasta do vault (`C:\Users\paulo\OneDrive\MyKB\Deadlands`).

| Livro | Offset | Marcadores | Trechos usados (PDF) | O que cobre |
|---|---|---|---|---|
| Savage Worlds - Edição Aventura (Revisada) | 2 | 793, 6 níveis | 21–24, 36–41 | tabelas de habilidades raciais (Construto = 8, Volumoso = −2), quadros, sombras de quadro |
| Deadlands - Livro de Regras (SWADE) | 2 | 524, 27 entre colchetes | 9–16 | 4 quadros (O Efeito Morgana, Caubóis e Zumbis, O "Sexo Frágil", Nativos Americanos), camadas de fundo, ilustração de página inteira |
| Deadlands - Compêndio (SWADE) | 2 | 230, 4 níveis | — (só `--so-pos`) | títulos |
| Deadlands - Hell on the High Plains | 2 | 79, 2 níveis | 9–16, 17–40 | marcadores rasos + fonte, soldado não detectado pelo Docling, cabeçalho de capítulo montado, página sem itens |
| Tormenta 20 - Jogo do Ano | 6 | nenhum | 18–28, 145–152, 286–294 | modo só-fonte, aberturas de capítulo, tabelas do Docling, falso quadro (Elfo) |
| Numenera - Descoberta | 1 | 1396, 6 níveis (Partes) | 22–30, 94–101, 222–230, 273–278 | Partes em `#`, criaturas com nível no título, tabelas, Lista de Cifras desalinhada |

Referências antigas: os `.md` gerados pelo `converter.py` original estão em
`testes/referencia/` (os quatro usados na regressão) e na raiz deste projeto
(outros livros, ex.: `Deadlands - Hell on the High Plains.md`, offset 2); servem
para comparar antes × depois. As versões **corrigidas à mão** dos três
primeiros livros estão no vault, em `...\Deadlands\Livros\`, e mostram o
resultado desejado de títulos e tabelas.

## 6. Como testar depois de uma mudança

1. **Compilar**: `.\venv\Scripts\python.exe -m py_compile converter_v2.py`
   (apague o `__pycache__` criado na raiz).
2. **Regressão rápida** (segundos, sem Docling nem Ollama):

   ```shell
   .\venv\Scripts\python.exe testes\regressao.py
   ```

   Roda `--so-pos` sobre `testes/referencia/*.original.md` (saídas da
   conversão **original**, antes das correções manuais feitas no vault) e
   compara as contagens do relatório. Valores esperados na versão atual:

   | Referência | Alterações | `[REVISAR]` |
   |---|---|---|
   | Savage Worlds | 964 | 85 |
   | Livro de Regras | 586 | 70 |
   | Compêndio | 267 | 18 |
   | Hell on the High Plains | 552 | 54 |

   (Hell on the High Plains passou de 463/51 para 464/52 com a remoção de
   cabeçalhos corridos, §4.10; em 2026-11-28 todas subiram com §4.16–4.19:
   cada união de parágrafo é uma linha no relatório.)

   Se uma mudança intencional alterar os números, compare os relatórios de
   `testes/saida/` com os da versão anterior (`diff` dos `.relatorio.txt`
   ordenados), confirme que só mudou o que devia e atualize `ESPERADO` em
   `testes/regressao.py` e esta tabela.
3. **Conversão real dos trechos** (minutos; um de cada vez por causa do Ollama):

   ```shell
   .\venv\Scripts\python.exe testes\trechos.py            # todos
   .\venv\Scripts\python.exe testes\trechos.py tormenta   # filtra pelo nome do PDF
   ```

   Cada trecho imprime o resumo do console e o que se espera dele (lista em
   `TRECHOS`, dentro do script). Grava numa pasta nova
   `testes/trechos_AAAAMMDD-HHMMSS/`.
4. Para conferir imagens, abrir a pasta `_files` do trecho; para títulos,
   `grep -n '^#'` no Markdown; para quadros, `grep -n '^> \[!'`.

As pastas `testes/saida/` e `testes/trechos_*/` são descartáveis.
`testes/referencia/` contém o texto integral dos livros (material com
direitos autorais): não publicar.

## 7. Limitações conhecidas

- Imagens recuperadas direto do PDF ficam no fim do bloco da página, não na
  posição exata.
- Quadros que não começam pelo título não são detectados (ex.: "Criando
  Outras Perícias", Savage Worlds PDF 38) — custo aceito da regra conservadora.
- Quadros continuam no ponto em que o Docling os leu; só são movidos quando
  partem uma frase **e** o modelo confirma (§4.12). Quadro entre parágrafos
  completos fica onde está.
- Texto que contorna ilustrações pode sair fora de ordem (ex.: Pinças do
  Bando de Filhotes de Carrapato, Livro de Regras pág. 178; "Pequenino", SWADE
  pág. 17). Ver `PENDENCIAS.md`.
- Tabelas de várias colunas desmontadas pelo Docling (ex.: veículos, roupas e
  Favores do Livro de Regras) não são reconstruídas; só são avisadas (§4.19).
- Marcadores podem usar nomes diferentes dos títulos impressos (ex.: "Raça" ×
  "Ancestralidade"): esses títulos ficam com nível relativo e `[REVISAR]`.
- O modo só-fonte é aproximado (31–69% de concordância com os marcadores).
- Cabeçalhos corridos que mudam a cada capítulo ("CAPÍTULO UM", "CAPÍTULO
  DOIS" no Tormenta 20, ~12% das páginas cada) não atingem o limite de 35% e
  ficam no texto; idem nomes de capítulo repetidos no cabeçalho.
- `--so-pos` não detecta quadros, não trata imagens e não move quadros.
- Uma conversão do Numenera (PDF 22–30) falhou uma vez sem mensagem e não se
  repetiu; agora há novas tentativas no Ollama (§4.13); se acontecer de novo,
  rodar sem filtrar a saída do console.
- Anotações do PDF (comentários de errata, ex.: "* Errata: Novato" no Compêndio)
  podem entrar no texto como parágrafos.

## 8. Histórico de decisões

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
- **Tabelas desalinhadas só avisadas**: corrigir exigiria inventar valores.
- Pasta de imagens `<nome>_files` (padrão das notas do vault), uma por arquivo
  de saída (antes, trechos diferentes sobrescreviam as imagens uns dos outros).
