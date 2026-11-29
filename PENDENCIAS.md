# Pendências do pdf2md

O que falta fazer. O que já foi implementado está descrito em
`PDF2MD.md` (§5); instruções para agentes em `AGENTS.md`. Cada item novo é
um passo (ou parâmetro de um passo) do pacote: ver `PDF2MD.md` §3.2.

## Resumo e ordem sugerida

| # | Item | Tipo |
|---|---|---|
| T | Cobertura de testes (84%; feito o combinado, sobra um caso do Docling falso) | infraestrutura |
| 1 | Reinserir o texto do PDF ausente do Markdown (o aviso já existe) | **correção (fidelidade)**, depois de medir |
| 2 | Coluna de margem com número de página salva como imagem (Numenera PDF 96) | medido: margem e arte não se separam; não implementar |
| 3 | Uniões de parágrafo recusadas pela trava do PDF (SWADE) | **feito, desligado: decidir se liga** |
| 4 | Itens de lista com continuação em maiúscula | **feito, desligado: decidir se liga** |
| 5 | Cabeçalhos corridos que variam por capítulo | medido: o Docling já os descarta; não implementar por ora |
| 6 | Casos ambíguos decididos pelo modelo | ideia |
| 7 | Reconstruir tabelas sem grade (e desalinhadas) pelas coordenadas | melhoria (difícil) |
| 8 | Ordem de leitura do texto em volta de figuras (fase 1, aviso, feita) | melhoria (difícil) |
| 9 | Imagens recuperadas na posição exata | melhoria |
| 10 | Quadros que não começam pelo título | limitação, sem solução definida |
| 11 | Continuação de tabela em linhas soltas (veículos, equipamentos) | **melhoria, proposta** (subcaso barato do 7) |
| 12 | `&amp;` do Docling no texto | **correção pequena, proposta** |
| — | Pequenas (`profile` sugerir limiar de fonte; `config` validar parâmetros) | limpeza |

As seções abaixo seguem a ordem desta tabela.

## Plano combinado com o usuário (2026-11-28)

Itens 6, 7, 9 e 10 ficam para depois. O resto, nesta ordem:

1. **Testes** (sem risco): T1 (Docling falso rodando na venv), T3 (unitários
   das travas), investigar a falha do `profile` do Hell, T4 (linha de comando,
   novas tentativas do Ollama). Depois medir com o `coverage` (já instalado na
   venv) e registrar os números.
2. **Fase 1 do item 8**: só o aviso `[REVISAR] possível texto fora de ordem`.
3. **Itens 3 e 4**: implementar cada regra **desligada por padrão**, rodar o
   `post` nos 4 livros e trazer a lista completa das uniões que ela faria. O
   usuário decide se liga. No item 4, o 2º item tem de terminar em ponto final.
4. **Item 5**: medir no Tormenta 20 inteiro (só pypdf) e listar cada linha que
   sairia, com página e altura. Implementar só depois do "implemente".
5. **Conversões de validação** (feitas em 2026-11-29; resultados nos itens 1
   e 2 e em "A validar"), só quando o usuário liberar o hardware: SWADE
   em modo `auto` (texto ausente, quadros movidos, §5.15/§5.23); Numenera
   inteiro com `--images ocr` e checkpoint, para medir o item 2 (descartar só
   se a separação margem × arte for limpa; senão, só avisar).
6. **No fim de tudo**: conversão completa e atualizada do SWADE, do Livro de
   Regras, do Compêndio e do Hell on the High Plains (o usuário vai separar
   essas versões). Tormenta 20 e Numenera não entram.

Projeto separado, não iniciado: tradução com dicionário oficial
(`PLANO_TRADUCAO.md`).

## Como os achados de 2026-11-28 foram obtidos

Rodada de `python -m tests.excerpts` (modo `auto`, modelo `gemma:gen`) revisada
pelo usuário e pelo agente; saídas em `tests/runs/excerpts_20261128-174407/`.
As correções 1–5 dessa rodada (texto sob figura, legendas duplicadas, colunas
grudadas, ilustração escondida por "Montante 5 shins", números de página como
imagem, títulos "Armas"/"Masmorras") estão em `PDF2MD.md` §5.4, §5.14, §5.15,
§5.22, §5.23 e §9. Para medir, foram gerados pontos de retomada do Docling de
todos os trechos (`tests/runs/ckpt/`, `--images ocr`); com eles cada passo roda
de novo em minutos (`PDF2MD.md` §7).

## A validar na próxima reconversão

- Deslocamento de quadros pelo modelo (§5.12): os 2 casos da rodada de
  2026-11-28 estavam certos; o do SWADE inteiro (2026-11-29, quadro "A Hora de
  Ouro") também. Conferir mais nos `[REVISAR] quadro movido` das conversões
  completas (`saida_livros/2026-11-29/`).
- SWADE em `auto` (2026-11-29): 4 avisos de texto fora de ordem (§5.25), todos
  reais (frase cortada por título ou quadro: PDF 38, 133, 142, 183). Os 55
  "Título dos marcadores não localizado" já existiam na conversão anterior.
- Falha sem mensagem (Numenera PDF 22–30, uma vez, antes da migração): em
  2026-11-28 repetiu 3 vezes ao gerar pontos de retomada (Numenera 273–278 e
  Livro de Regras 19–19, código de saída 127). Com `python -X faulthandler` o
  rastro mostra **`Windows fatal exception: code 0xc0000374`** (corrupção de
  heap) dentro de `DocumentConverter.convert` do Docling, em threads nativas;
  intermitente (a mesma página converteu na tentativa seguinte, e com
  `checkpoint_out` falhou de novo). Não é do pacote. Se incomodar: testar
  `--engine-set num_threads=1`, ou atualizar docling/onnxruntime/torch.

- Correções de 2026-11-28 (§5.15, §5.23): foram medidas só com `--images ocr`
  nos 12 trechos. Na próxima rodada com o modelo (`tests.excerpts`) e nas
  conversões completas, conferir os `[REVISAR] texto do PDF coberto por figura,
  reinserido no parágrafo` e `texto de outra coluna separado` (nenhum errado nos
  trechos), e se alguma figura com texto real deixou de ser transcrita quando
  devia (ex.: placa ou cartaz com texto do PDF por cima).

- Aviso de texto do PDF ausente (§5.24, 2026-11-28): medido só nas conversões
  antigas dos 4 livros e nos 12 trechos. Nas próximas conversões completas
  (`saida_livros/`), contar os `[REVISAR] texto do PDF ausente do Markdown`,
  abrir uma amostra no PDF e anotar quantos são perda real × índice/tabela/créditos.
  É a medição que decide o item 1.

Confirmado na rodada de 2026-11-28 e retirado daqui: título "ARQUÉTIPOS DO
VELHO OESTE" inteiro (§5.22).

## Cobertura de testes

Levantamento de 2026-11-28 (sem ferramenta de cobertura: o `coverage` não está
instalado na venv). 34 testes, em `PDF2MD.md` §7.

| Teste | Tipo | Cobre |
|---|---|---|
| `test_config`, `test_pipeline`, `test_document` | unitário | config e `extends`, validação do pipeline, visões do Document, nível do relatório |
| `test_figure_text` | unitário | funções de `detect_title_banners` e `split_jumped_text` |
| `test_missing_text` | unitário | `warn_missing_text`; junção do "PARTE N:" está em `test_config` |
| `test_regression_post` | referência | todos os passos `post` e `box_callouts`, 4 livros, byte a byte |
| `test_regression_profile` | referência | `profile` e offset (falha no Hell: ver Pequenas) |
| `test_regression_fake_docling` | referência | motor `docling`, passos `process`, figuras, quadros, `move_boxes` (OCR e modelo falsos) |
| `tests.excerpts` | manual | conversão real; não confere nada, a saída é revisada à mão |

**Lacunas, da mais séria para a menor:**

1. **O teste do Docling falso é pulado na venv do Windows** (o Docling real está
   instalado). Numa rodada normal ficam sem teste os passos `process`
   (`detect_title_banners`, `handle_figures`, `mark_boxes`,
   `read_embedded_images`, `split_jumped_text`), o motor, `vision/reader` e
   `move_boxes`: ~1.400 das ~4.600 linhas, onde estão as regras mais arriscadas.
   Hoje só rodam escondendo o Docling à mão (§7) ou no shell Linux do agente.
2. **As referências detectam mudança, não erro**: são as saídas do protótipo;
   um erro que já estava nelas passa.
3. **Sem os arquivos fora do git, quase nada roda**: num clone limpo só os
   unitários; as regressões são puladas (sem falhar).
4. **Passos `post` sem teste unitário**, cobertos só pela regressão (que, ao
   quebrar, não diz qual regra falhou): `clean_characters`,
   `remove_repeated_lines`, `remove_side_tabs`, `measure_fonts`,
   `insert_missing_headings`, `rebuild_roll_tables`, `join_hyphenation`,
   `join_split_paragraphs`/`join_split_list_items` (trava do PDF),
   `table_section_rows`, `box_callouts`.
5. **Sem teste nenhum**: linha de comando (`cli.py`, inclusive `--report`),
   novas tentativas do Ollama (`vision/ollama.py`), ponto de retomada
   (`checkpoint_in`/`checkpoint_out`).

**Feito em 2026-11-28/29:** (1) o Docling falso roda na venv (subprocesso);
(2) `coverage` instalado e medido; (3) unitários das travas, com texto inventado
(`tests/test_rules.py`: trava do PDF nas uniões, marca d'água, falsos títulos,
trava de posição, continuação em maiúscula); (4) linha de comando e novas
tentativas do Ollama (`tests/test_cli_ollama.py`); a falha do `profile` do Hell
era de ambiente (referência regravada, `PDF2MD.md` §9).

**Cobertura** (suíte inteira num processo, Docling escondido, 2026-11-29): **84%**
das linhas de `pdf2md/`. Abaixo de 75%:

| Arquivo | Cobertura | Por quê |
|---|---|---|
| `vision/ocr.py` | 0% | nos testes o OCR é sempre o falso |
| `steps/process/split_jumped_text.py` | 29% | os casos (Tormenta 20 PDF 25, Numenera PDF 24) não estão nos 3 livros do Docling falso |
| `steps/output/move_boxes.py` | 55% | o modelo falso responde por paridade do tamanho do prompt |
| `engines/docling_export.py` | 62% | resgate de página vazia e caminhos de erro |
| `cli.py` | 71% | `convert` e `profile --save` |
| `steps/process/handle_figures.py` | 73% | ornamento de quadro, número de página desenhado, figura repetida |
| `config.py` | 73% | erros de `extends` |

**Próximo, se valer:** um caso do Docling falso com página do Tormenta 20 ou do
Numenera, para cobrir `split_jumped_text` e `handle_figures`; o resto é baixo
risco.

## Reinserir o texto do PDF ausente do Markdown

O aviso existe (`warn_missing_text`, `PDF2MD.md` §5.24). O caso que o motivou
(Numenera PDF 29: o Docling partiu o fim do parágrafo do glaive em itens de uma
linha e perdeu "outras são mais egoístas. Seja como for," e "o lugar deles
costuma ser no meio da briga.") hoje sai certo com a correção de §5.15. Nas
conversões antigas dos 4 livros, os trechos ausentes eram sobretudo balões de
fala de personagens (SWADE: Red, Gabe), créditos/ficha catalográfica, um
parágrafo (Livro de Regras PDF 94, Domínio), fichas de personagem e um quadro
(Hell PDF 7 e 61). **SWADE inteiro, modo `auto` (2026-11-29,
`tests/runs/swade_auto/`):** 7 avisos, todos perda real. São 5 balões de fala
(PDF 139, 170, 181, 186, 193), os créditos/ficha catalográfica (PDF 4) e uma
linha de tabela (PDF 99, "M5A1 Stuart": só o nome ficou no Markdown). Os balões
não têm lugar inequívoco no texto, porque ficam soltos sobre a arte; o mais
seguro seria recuperá-los como citação abaixo da página com `[REVISAR]`.
Conversões finais de 2026-11-29 (`saida_livros/2026-11-29/`): Livro de Regras
4, Compêndio 1, Hell 4, The Abominable 4 avisos. No The Abominable, a PDF 105
perdeu uma frase do corpo ("as strange as the Arnold Ice Cave. Unlike other
caves in the Badlands,"), que é um bom caso-base para a reinserção. **Próximo passo:** contar os avisos nas conversões completas
novas; se a perda real for frequente, reinserir só quando o lugar for inequívoco
(como em §5.15: o fim de A e o começo de B colados no Markdown e o trecho entre
eles no PDF), e recuperar os demais abaixo do bloco da página com `[REVISAR]`.

## Coluna de margem com número de página salva como imagem

Numenera PDF 96 (`ilustracao_002` do trecho 94–101): o Docling tratou a coluna de
margem (arte decorativa + referências "Berserkers, p. 83"… + caixa REFERÊNCIA +
número "95") como uma figura. O texto real é recuperado (§5.15), mas a arte fica
salva como imagem. Não foi descartada porque é grande (276×550) e tem texto além
do número; o retrato com "27" (PDF 28, 284×450) é parecido e é arte de verdade.
**Ideia:** figura colada à borda da página, estreita (largura ≤ ~25% da página),
que contém o número da página impressa **e** outro texto real → manter o texto e
descartar a imagem; medir no Numenera inteiro (`profile` + checkpoint) quantas
figuras caem nisso e abrir as imagens antes.

**Medido (2026-11-29), Numenera inteiro (`tests/runs/numenera_full/`,
`--images ocr`): proposta é não implementar.** Das 699 figuras do Docling, 59
são estreitas (< 30% da largura), altas (> 25% da altura) e coladas à borda; 33
contêm o número da página impressa e 12 têm o número e mais de 40 caracteres de
outro texto. A separação margem × arte **não é limpa**: a faixa da margem traz
sempre a arte decorativa da borda, e várias trazem também uma ilustração de
verdade no mesmo recorte (PDF 174 `ilustracao_181`: personagem + "173"; PDF
354 `ilustracao_357`: personagem + "Artefatos, p. 289"… + "353"; PDF 28
`ilustracao_037`: retrato + "27"). Descartar perderia arte. O texto dessas
faixas já é recuperado pelo §5.15 com `[REVISAR] texto do PDF engolido por
figura` (ex.: PDF 96, "Berserkers, p. 83"… no Markdown e no relatório). Ou
seja, o aviso já existe, e só sobra uma imagem decorativa a mais. Se um dia
valer, o caminho seria recortar a imagem tirando a faixa de texto, não
descartá-la. Script da medição: figuras do JSON do Docling × peças do pypdf
dentro da caixa (`positioned_pieces`).

## Uniões de parágrafo recusadas pela trava do PDF

**Implementado, desligado por padrão; aguarda a decisão do usuário** (2026-11-28,
`PDF2MD.md` §5.18). `join_split_paragraphs.position_check`: quando a trava do
texto falha, aceita a união se A é a última linha da coluna e B a primeira da
coluna seguinte (mesma página ou a próxima), com a mesma fonte e o mesmo
tamanho. Medição: 4 referências → 4 uniões novas, todas certas, e as 2 recusas
que eram uniões erradas continuam recusadas; conversão completa do SWADE → 7
uniões, todas certas. "Pequenino" continua recusado. **Decidir:** ligar por
padrão (regrava as referências do `post`: só o SWADE muda, 4 parágrafos unidos).

## Itens de lista com continuação em maiúscula

**Implementado, desligado por padrão; aguarda a decisão do usuário** (2026-11-28,
`PDF2MD.md` §5.21). `join_split_list_items.uppercase_continuation`: A "Nome:
texto" sem pontuação final + B em maiúscula, curto (até 40), sem ":" e terminado
em ponto, com a trava do PDF. Medição nas 4 referências: 13 uniões, todas certas
("Destemido: Imune a Medo e ⟂ Intimidar.", "…por ⟂ Penumbra ou Escuridão.").
Os "23 casos" anotados antes eram de uma conversão antiga; na conversão
completa atual do Livro de Regras, 3 desses itens já vêm inteiros do Docling e
1 continua partido. **Decidir:** ligar por padrão (regrava as referências do
`post`: Livro de Regras 9, Compêndio 1, Hell 3 itens unidos).

## Cabeçalhos corridos que variam por capítulo

**Medido (2026-11-28); proposta: não implementar por enquanto.** No Tormenta 20
(407 págs., só pypdf), "Capítulo Um"…"Capítulo Nove" (3–12% das páginas cada,
44% somados) e os nomes de capítulo ("Construção de personagem", "Magia",
"Ameaças"…) ficam **todos na altura 0,03** (borda inferior), em sequências
contínuas de páginas. O que é conteúdo fica em outra altura: abertura de
capítulo "Capítulo" (0,58) e o cabeçalho de tabela "Nível Habilidades de
Classe" (0,88, páginas isoladas). A separação seria limpa. **Mas** nos 3 trechos
do Tormenta 20 convertidos com o Docling (28 págs.) nenhum desses rodapés
aparece no Markdown: o Docling já os descarta (rodapé de página). A pendência
vinha de conversões antigas. Reabrir só se aparecerem numa conversão completa
do Tormenta 20 ou com outro motor; a regra seria: mesma linha (ou "capítulo +
palavra") em 8+ páginas, sempre na faixa da borda (altura ≤ 0,06 ou ≥ 0,94), em
sequências de páginas; remover só nas páginas onde o PDF a tem nessa faixa.

## Casos ambíguos decididos pelo modelo

Em vez de criar uma regra nova para cada caso ambíguo, mandar ao modelo local
só os itens que o script já marca como `[REVISAR]` e que têm resposta curta
(ex.: "este texto é título de seção ou nome de tabela?", "esta imagem é
conteúdo ou fundo decorativo?"). Manter a decisão conservadora quando a
resposta for duvidosa e registrar no relatório. Custo: tempo (Ollama com
paralelismo 1); limitar o número de consultas.

## Reconstruir tabelas sem grade pelas coordenadas do PDF

Situação: hoje só há o **aviso** `[REVISAR] possível tabela não reconhecida`
(PDF2MD §5.19). Discutido com o usuário em 2026-11-28; ficou para depois por
ser o item mais pesado e de maior risco.

**Problema.** Tabelas sem linhas de grade, às vezes com fundo decorado, são lidas
pelo Docling como texto solto. Cada célula vira uma linha ou um item de lista, e
colunas numéricas podem ir parar no meio de outro bloco.

**Casos-base (usar como teste):**

| Livro | Pág. impressa (PDF) | Tabela | Como saiu |
|---|---|---|---|
| Deadlands Livro de Regras | 36 (38) | Veículos terrestres e aquáticos | cabeçalho numa linha ("Carroção Tamanho Manob. Vel. Máx. Resistência Trip. Custo"), valores em itens "- +1", "- 19 km/h" |
| Deadlands Livro de Regras | 38 (40) | Roupas; Elixires e Tônicos | "Item / Custo Peso" soltos; alguns itens viraram `######` |
| Deadlands Livro de Regras | 62 (64) | Favores | texto e coluna de números separados; "2", "3", "4" foram parar no meio do bloco do MNEMÔRIZADOR |
| SWADE | (PDF 83, 99) | Armaduras; veículos | cabeçalho de colunas fora de tabela, 61 valores soltos |

**Abordagem proposta:**

1. Partir das páginas avisadas por `warn_unrecognized_tables` (novo passo
   `rebuild_grid_tables`, depois dele).
2. Pelo pypdf (`visitor_text`), pegar palavras com x/y. Delimitar a região da
   tabela: do cabeçalho de colunas (linha com `COLUMN_WORDS`) até a próxima
   linha que não se alinha às colunas (ou um título).
3. Achar as colunas pelos x iniciais recorrentes (agrupar com tolerância
   ~3 pt); as linhas, pelo y. Linhas de "Observações: …" que ocupam a largura
   toda viram uma linha própria (ou célula mesclada) abaixo do item.
4. Montar a tabela Markdown e **substituir** no Markdown o trecho
   correspondente (do cabeçalho solto até o último valor solto).
5. Conferência obrigatória antes de substituir: todos os números/valores da
   região do PDF aparecem na tabela, e todo o texto removido do Markdown está na
   tabela. Se falhar, só avisa (como hoje).
6. Cada tabela reconstruída vai para o relatório como `[REVISAR]`.

**Riscos:** colunas com texto que quebra em duas linhas (nome do veículo),
cabeçalhos em duas linhas ("Vel. Máx." / "(Km/H)"), tabelas lado a lado em duas
colunas da página, Favores (texto longo à esquerda, número à direita).

**Alternativa barata:** recortar a região da tabela como imagem e deixá-la junto
do texto, para conferência manual.

**Tabelas desalinhadas pelo Docling (mesmo caminho).** `warn_misaligned_tables`
só avisa. Exemplos: Lista de Cifras do Numenera (PDF 275–276: faltam os números
1–20, "49 50" numa célula), Índice do Livro de Regras (PDF 5: entradas
fundidas). Nunca preencher valores ausentes por dedução.

## Ordem de leitura do texto em volta de figuras

Situação: **fase 1 feita** (2026-11-28): o aviso `[REVISAR] possível texto fora
de ordem` (`warn_out_of_order`, `PDF2MD.md` §5.25) pega o "Pequenino" e frases
cortadas por quadro, título ou tabela (12 avisos nas conversões completas, todos
verdadeiros). Falta a fase 2 (reordenar), que precisa das coordenadas: o caso
"Pinças" não é detectável pela ordem do texto do pypdf.

**Problema.** Quando o texto contorna uma ilustração, o Docling ordena os
pedaços pela altura, não pela coluna, e intercala trechos de colunas diferentes.

**Casos-base:**
- SWADE pág. 17: a seção "Pequenino" ocupa a primeira coluna inteira; o texto
  depois das imagens é dela, e o trecho "metro de altura…" sai embaralhado
  (completo, mas fora de ordem). Aparece no relatório como união recusada:
  "Medem cerca de um ⟂ em seu cenário".
- Livro de Regras pág. 178: Pinças do Bando de Filhotes de Carrapato.

**Abordagem proposta (conservadora):**
1. Detectar: pedaços de uma página cujo x inicial (pypdf) é de uma coluna, mas que
   aparecem na leitura do Docling entre pedaços de outra coluna; ou a trava do
   PDF da união de parágrafos falhando (o fim de A seguido, no PDF, de um texto que
   está em outro bloco).
2. Primeiro só marcar `[REVISAR] possível texto fora de ordem` com a página.
3. Reordenar (por coluna e depois por y) só depois de medir em vários casos, e
   conferindo que o texto reordenado tem as mesmas palavras.

## Imagens recuperadas na posição exata

Imagens que o Docling não detectou e foram recuperadas do PDF vão para o fim
do bloco da página. A posição vertical da imagem (pypdf) e a dos itens de
texto (Docling `prov.bbox`) permitiriam inseri-las entre os parágrafos certos.

## Quadros que não começam pelo título

A regra conservadora exige que o primeiro item do grupo seja o título do
quadro. Quadros cujo título é lido depois do primeiro parágrafo, ou que não
têm título, não são detectados (ex.: "Criando Outras Perícias", Savage Worlds
PDF 38). Possível caminho: aceitar título em qualquer posição se todo o resto
do grupo for contínuo e estiver dentro da mesma imagem de fundo; medir falsos
positivos no Tormenta 20 (página do Elfo, PDF 28) antes de adotar.

## Continuação de tabela em linhas soltas

Achado na revisão das conversões finais (2026-11-29). Quando uma tabela de
fichas (nome + 6 valores + "Notas"/"Observações") continua na página seguinte,
ou tem os rótulos das colunas intercalados, o Docling solta cada célula numa
linha própria; às vezes o nome vira título `######`. Casos: SWADE PDF 98–99
(veículos militares, 11 linhas), Livro de Regras PDF 38 (terrestres e
aquáticos, 9), PDF 44–45 (terrestres, aquáticos e aéreos, 12), PDF 40–41
(roupas, elixires, dispositivos: Item | Custo | Peso, 21). O aviso
`warn_unrecognized_tables` já aponta todos ("valores soltos", "cabeçalho de
colunas fora de tabela"). **Ideia:** com o número de colunas conhecido (tabela
anterior ou cabeçalho solto), montar a linha com o nome + N valores seguidos +
a nota, e aceitar **só se** "nome+valores" (compactado, com `−`/`–` → `-`)
aparecer em sequência no texto pypdf da página; senão, não mexer. Foi assim
que as saídas de 2026-11-29 foram corrigidas à mão (scripts em "Correções
manuais", abaixo): todas as 53 linhas conferiram com o PDF.

## `&amp;` do Docling no texto

A exportação do Docling escapa `&` como `&amp;` (96 ocorrências nas conversões
finais: "Smith &amp; Robards", "The Quick &amp; The Dead"; também nas
referências de `tests/reference/`). O Obsidian mostra `&` no modo de leitura,
mas a busca por "Smith & Robards" não acha. **Proposta:** trocar `&amp;` por `&`
fora de blocos de código (um passo `post` pequeno). Não mexer em `&#124;` (barra
dentro de célula de tabela, 8 ocorrências). Muda as referências do `post`
(Compêndio 13, Livro de Regras 17, Hell 39).

## Correções manuais nas saídas de 2026-11-29

Feitas pelo agente em `saida_livros/2026-11-29/` depois da conversão. Uma
reconversão as desfaz.

- **Compêndio**: título "## REGRAS DOS CAMPOS DE CAÇA" (PDF 79; a 2ª linha tinha
  sido apagada como aba lateral, bug corrigido no pacote, §5.17); legendas do
  mapa da PDF 111 ("A O G rupo entra aqui…", "### B", "### C") num callout
  recolhido "Texto do mapa".
- **Livro de Regras**: parágrafo "Um manitu particularmente astuto pode
  'guardar'…" reinserido (PDF 94, antes de "Um Atormentado com Domínio zero");
  tabelas de veículos (PDF 38, 44–45) e de equipamentos (PDF 40–41)
  reconstruídas.
- **Hell on the High Plains**: PDF 61, frase "“What on earth is this place?!”
  … the secrets they’ve found." reinserida após "…and asking,"; item "Have we
  seen totems…" juntado a "to know more (see Totem Vandals on page 68)."; tabela
  "d4 | Discovery" movida, com sua legenda "YANKTON TUNNEL ENCOUNTERS" como
  título, para o fim da página 59.
- **The Abominable**: PDF 105, "as strange as the Arnold Ice Cave. Unlike other
  caves in the Badlands," reinserido; legendas do mapa de Tillamook Rock (PDF
  128, "X", "Sprung", "Grotto"…) num callout recolhido "Texto do mapa".
- **SWADE**: tabela de veículos militares (PDF 98–99) completada; tabelas de
  armaduras (PDF 83) com cabeçalho e a linha solta "Armadura Corporal".
- **Todos**: `&amp;` → `&`.
- **Segunda rodada** (a pedido do usuário: limpar os relatórios e listar o
  pendente): 74 hífens de palavras compostas restaurados; 109 frases e itens de
  lista partidos unidos, cada um confirmado no texto pypdf; 2 trechos
  reinseridos; os 10 avisos de texto fora de ordem reais resolvidos. A lista
  completa está em `saida_livros/2026-11-29/PENDENTES.md`, junto com o que
  ficou pendente. Os relatórios dessa pasta foram limpos dos itens resolvidos.

Scripts (pasta temporária do agente, podem sumir): `lr_vehicles.py`,
`lr_vehicles36.py`, `lr_items.py`, `join_open_items.py`, `join_open_lines.py`,
`clean_reports.py`. Cada um confere no texto pypdf antes de gravar.

## Achados da revisão das saídas de 2026-11-29 (para o conversor)

Problemas que as correções manuais mostraram e que o conversor deveria pegar.
Nenhum foi implementado; todos são candidatos a regra medida.

- **Hífen de palavra composta perdido na quebra de linha** ("bem-sucedido" →
  "bemsucedido", "ghost-rock" → "ghostrock"): 74 casos nos 5 livros. Ideia: ao
  juntar "x-⏎y", manter o hífen quando "x-y" aparece no meio de uma linha em
  algum lugar do PDF e "xy" nunca aparece. Medido assim nas saídas: nenhum falso
  positivo visto.
- **Linha de conteúdo igual ao rodapé removida** (Compêndio PDF 114: "MARIO DEL
  FARRO: Use o Cidadão de" + "Deadlands: O Oeste Estranho." perdeu a 2ª linha,
  igual ao rodapé "DEADLANDS: O OESTE ESTRANHO"). Ideia para
  `remove_repeated_lines`: não remover a linha inteira quando o bloco anterior
  termina em frase aberta, ou quando ela tem pontuação final e o rodapé não.
- **Frase partida com pedaços curtos não gera aviso** (SWADE PDF 19, Pequeninos:
  "SORTE: … adicional por" + "sessão de jogo." e o item "TAMANHO -1" foram para
  depois das imagens da ancestralidade seguinte). `warn_out_of_order` só olha
  blocos com 40+ caracteres. Ideia: avisar de item de lista ou parágrafo que
  termina em palavra que não fecha frase ("de", "por", "the"…) quando a
  continuação não vem em seguida.
- **Frases partidas com continuação logo depois, não unidas**: 109 nas saídas.
  Parte é o item 4 (continuação em maiúscula, desligado); parte atravessa uma
  imagem ou marcador de página. O critério que usei à mão (PDF confirma A→B;
  B começa em minúscula, "(" ou número, ou é curto, termina em ponto e não tem
  "Nome:") não errou nenhum dos 109 casos; vale medir como regra.
- **Ícone de Carta Selvagem como "c"** (Deadlands: ~260 ocorrências, "### c
  VIÚVA CHOROSA", "cCYRUS"): a fonte de símbolos desenha o ícone com a letra
  "c". Decidir a representação com o usuário (`PENDENTES.md` §1) e trocar no
  `post`, só quando o "c" vem da fonte de símbolos (pypdf dá o nome da fonte).
- **Relatório sem os casos das uniões**: corrigido (`report.py`, `PDF2MD.md` §9).

## Pequenas

- O modo perfil não sugere `--limiar-fonte` automaticamente.

- O comando `config` mostra a config final mas não valida passos e parâmetros
  (só ao converter, quando o pipeline é montado). Validar ali também ajudaria a
  achar erro de digitação antes de uma conversão longa.
