# Pendências do pdf2md

O que falta fazer. O que já foi implementado está descrito em
`PDF2MD.md` (§5); instruções para agentes em `AGENTS.md`. Cada item novo é
um passo (ou parâmetro de um passo) do pacote: ver `PDF2MD.md` §3.2.

## Resumo e ordem sugerida

| # | Item | Tipo |
|---|---|---|
| 1 | Reinserir o texto do PDF ausente do Markdown (o aviso já existe) | **correção (fidelidade)**, depois de medir |
| 2 | Coluna de margem com número de página salva como imagem (Numenera PDF 96) | correção |
| 3 | Uniões de parágrafo recusadas pela trava do PDF (SWADE) | melhoria |
| 4 | Itens de lista com continuação em maiúscula | melhoria |
| 5 | Cabeçalhos corridos que variam por capítulo | melhoria |
| 6 | Casos ambíguos decididos pelo modelo | ideia |
| 7 | Reconstruir tabelas sem grade (e desalinhadas) pelas coordenadas | melhoria (difícil) |
| 8 | Ordem de leitura do texto em volta de figuras | melhoria (difícil) |
| 9 | Imagens recuperadas na posição exata | melhoria |
| 10 | Quadros que não começam pelo título | limitação, sem solução definida |
| — | Pequenas (teste do `profile` do Hell, ferramentas do vault, `profile` sugerir limiar de fonte) | limpeza |

As seções abaixo seguem a ordem desta tabela.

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
  2026-11-28 estavam certos; conferir mais casos nos `[REVISAR] quadro movido`
  de conversões completas (`saida_livros/`).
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

## Reinserir o texto do PDF ausente do Markdown

O aviso existe (`warn_missing_text`, `PDF2MD.md` §5.24). O caso que o motivou
(Numenera PDF 29: o Docling partiu o fim do parágrafo do glaive em itens de uma
linha e perdeu "outras são mais egoístas. Seja como for," e "o lugar deles
costuma ser no meio da briga.") hoje sai certo com a correção de §5.15. Nas
conversões antigas dos 4 livros, os trechos ausentes eram sobretudo balões de
fala de personagens (SWADE: Red, Gabe), créditos/ficha catalográfica, um
parágrafo (Livro de Regras PDF 94, Domínio), fichas de personagem e um quadro
(Hell PDF 7 e 61). **Próximo passo:** contar os avisos nas conversões completas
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

## Uniões de parágrafo recusadas pela trava do PDF

No SWADE, 10 uniões certas foram recusadas ("Isso ajudará ⟂ as personagens", "em
sua ⟂ maioria"), porque o pypdf lê os quadros laterais no meio da coluna e a
continuação fica a mais de 250 caracteres do fim de A no texto do PDF. Ideia:
fazer a trava pela **posição** em vez da ordem do texto. A termina no pé de uma
coluna ou página, B começa no topo da coluna ou página seguinte, e as duas partes
têm a mesma fonte e o mesmo tamanho. Assim o caso "Pequenino" continua recusado,
porque lá A não termina no pé da coluna.

## Itens de lista com continuação em maiúscula

A §5.21 só une a continuação em minúscula. Falta o caso "- Destemido: Imune a
Medo e" + "- Intimidar." (23 casos no Livro de Regras). Não unir só por "sem
Nome:": "…ou" + "Escolher uma Vantagem" são opções diferentes. Ideia: exigir
que o 1º item tenha o padrão "Nome:" e o 2º seja curto, sem ":" e terminado em
ponto; medir os falsos positivos antes. Usar a mesma trava do PDF.

## Cabeçalhos corridos que variam por capítulo

"CAPÍTULO UM", "CAPÍTULO DOIS" no Tormenta 20 (~12% das páginas cada) não
atingem o limite de 35% da §5.10; idem nomes de capítulo no cabeçalho. Ideia:
tratar "capítulo + palavra" como um padrão só e exigir a mesma altura na
página; medir no Tormenta 20 antes. Nunca repetir a marca d'água no relatório
(dados pessoais).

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

Situação: **pendente**, nem detectado nem corrigido (só a união de parágrafos
recusa juntar os pedaços fora de ordem; PDF2MD §5.18).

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

## Pequenas

- `tests.test_regression_profile` falha no Hell on the High Plains (contagens de
  fonte 90796 × 90799 e 1015 × 1028), também no código anterior às mudanças de
  2026-11-28 (conferido com `git stash`). Provavelmente versão do pypdf
  diferente da que gravou a referência. Conferir a versão e regravar
  (`python -m tests.update_golden profile`) se a diferença for só essa.

- `ferramentas/conferir_notas.py` e `ver.py` dependem do vault do Obsidian
  (fora do escopo); apagar ou adaptar.

- O modo perfil não sugere `--limiar-fonte` automaticamente.
