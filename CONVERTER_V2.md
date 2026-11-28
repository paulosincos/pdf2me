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
.\venv\Scripts\python.exe -m pip install docling pypdf
```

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
```

| Opção | Efeito |
|---|---|
| `OFFSET` | (página do PDF) − (página impressa). Ex.: pág. 1 do livro = pág. 3 do PDF → 2 |
| `--paginas=A-B` | converte só as páginas A a B do PDF; saída `<nome>.pA-B.md` e imagens em `<nome>.pA-B_files` |
| `--modelo=NOME` | modelo de visão do Ollama (padrão `gemma:gen`) |
| `--sem-marcadores` | ignora os marcadores do PDF e usa só o tamanho da fonte (útil para testar o modo de PDFs sem marcadores) |
| `--limiar-fonte=3.5%` | fração mínima de títulos para um tamanho de fonte ganhar nível próprio (ver §4.3) |
| `--so-pos` | grava `<nome>.pos.md`, sem alterar o original. **Não** detecta quadros nem trata imagens (isso precisa do documento do Docling) |

Saídas:

- `<nome>.md` — o Markdown, com marcadores `` `📄 Pág. X` `` (página impressa).
- `<nome>_files/` — ilustrações (`ilustracao_NNN.png`, `pagina_NNN.png`).
- `<nome>.relatorio.txt` — tudo o que o pós-processamento alterou. Linhas com
  `[REVISAR]` são decisões incertas que valem conferência no PDF.

Como descobrir o offset à mão (até existir o `--offset=auto`): abrir algumas
páginas espalhadas do PDF, achar o número impresso no rodapé/cabeçalho e
calcular a diferença; ela deve ser a mesma em todo o livro.

## 3. Fluxo (ordem das etapas)

`main()` → `converter_pdf()` → `pos_processar()` → `aplicar_callouts()` → grava.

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

1. `ler_marcadores()` + `Fontes` — marcadores e tamanhos de fonte.
2. `corrigir_titulos()` — nível de cada título (§4.1–4.3).
3. `inserir_titulos_ausentes()` — títulos dos marcadores que o Docling perdeu.
4. `reconstruir_tabelas()` — tabelas de rolagem que viraram listas (§4.7).
5. `avisar_tabelas_suspeitas()` — só avisa (§4.7).
6. `juntar_paginas()`, `tirar_marcadores_de_tabelas()`,
   `linhas_de_secao_em_tabelas()`, `juntar_hifenizacao()`.

**Por último**, `aplicar_callouts()` transforma os blocos marcados `⟦Qn⟧` em
callouts `> [!note] Título`. Tem de ser **depois** do pós-processamento: ele
ignora linhas que começam com `>`, e os títulos/tabelas de dentro dos quadros
precisam ser corrigidos antes.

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
   | Savage Worlds | 905 | 77 |
   | Livro de Regras | 490 | 60 |
   | Compêndio | 230 | 13 |
   | Hell on the High Plains | 463 | 51 |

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
- Quadros continuam no ponto em que o Docling os leu, às vezes no meio de uma
  frase do texto principal.
- Texto que contorna ilustrações pode sair fora de ordem (ex.: Pinças do
  Bando de Filhotes de Carrapato, Livro de Regras pág. 178).
- Tabelas de várias colunas desmontadas pelo Docling (ex.: veículos do Livro
  de Regras) não são reconstruídas; tabelas desalinhadas só são avisadas.
- Marcadores podem usar nomes diferentes dos títulos impressos (ex.: "Raça" ×
  "Ancestralidade"): esses títulos ficam com nível relativo e `[REVISAR]`.
- O modo só-fonte é aproximado (31–69% de concordância com os marcadores).
- Marcas d'água e cabeçalhos corridos entram no texto (ex.: Tormenta 20).
- `--so-pos` não detecta quadros nem trata imagens.
- Uma conversão do Numenera (PDF 22–30) falhou uma vez sem mensagem e não se
  repetiu; se acontecer de novo, rodar sem filtrar a saída do console.

## 8. Histórico de decisões

- **Exportar o documento inteiro** em vez de página por página: o original
  quebrava tabelas e repetia cabeçalhos na virada de página.
- **Na dúvida, manter a imagem**: o original descartava toda figura cuja
  descrição não tivesse "DESENHO"; como o Docling não descreve figuras com
  menos de 5% da página, ilustrações pequenas sumiam (sobrava só
  `<!-- image -->`).
- **Marcadores primeiro, fonte depois, relativo por último**: marcadores são a
  fonte mais confiável da hierarquia; a fonte cobre PDFs sem marcadores.
- **Quadros só marcados, nunca movidos** (por enquanto): mover texto tomado
  por quadro por engano bagunçaria a ordem de leitura sem chamar atenção.
- **Tabelas desalinhadas só avisadas**: corrigir exigiria inventar valores.
- Pasta de imagens `<nome>_files` (padrão das notas do vault), uma por arquivo
  de saída (antes, trechos diferentes sobrescreviam as imagens uns dos outros).
