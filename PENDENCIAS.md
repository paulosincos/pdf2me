# Pendências do pdf2md

O que falta fazer. O que já foi implementado está descrito em
`PDF2MD.md` (§5); instruções para agentes em `AGENTS.md`. Cada item novo é
um passo (ou parâmetro de um passo) do pacote: ver `PDF2MD.md` §3.2.

## Resumo e ordem sugerida

| # | Item | Tipo |
|---|---|---|
| 1 | Texto perdido pelo Docling perto de figura, fora da caixa dela (Numenera PDF 29) | **correção (fidelidade)** |
| 2 | Coluna de margem com número de página salva como imagem (Numenera PDF 96) | correção |
| 3 | "PARTE N:" em negrito separado do título da Parte (Numenera) | melhoria |
| 4 | Uniões de parágrafo recusadas pela trava do PDF (SWADE) | melhoria |
| 5 | Itens de lista com continuação em maiúscula | melhoria |
| 6 | Cabeçalhos corridos que variam por capítulo | melhoria |
| 7 | Casos ambíguos decididos pelo modelo | ideia |
| 8 | Reconstruir tabelas sem grade pelas coordenadas | melhoria (difícil) |
| 9 | Ordem de leitura do texto em volta de figuras | melhoria (difícil) |
| 10 | Imagens recuperadas na posição exata | melhoria |
| 11 | Quadros que não começam pelo título | limitação, sem solução definida |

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

Confirmado na rodada de 2026-11-28 e retirado daqui: título "ARQUÉTIPOS DO
VELHO OESTE" inteiro (§5.22).

## Texto perdido pelo Docling perto de figura, fora da caixa dela

Numenera PDF 29 (achado em 2026-11-28, ao medir a correção do texto sob figura):
o parágrafo do glaive termina em "…Algumas vezes eles agem na defesa de seus
companheiros, em outras são mais egoístas. Seja como for, o lugar deles costuma
ser no meio da briga." O Docling partiu o fim em itens de uma linha e perdeu
"outras são mais egoístas. Seja como for," (fora da caixa da figura da guerreira)
e "o lugar deles costuma ser no meio da briga." (dentro da caixa). A reinserção
de §5.15 não se aplica: não há lacuna inequívoca (o trecho antes do perdido
também sumiu). **Ideia:** procurar, por página, texto do PDF que não aparece em
nenhum item (compacto, com a mesma regra de linha curta de §5.15) e, primeiro,
só avisar `[REVISAR] texto do PDF ausente do Markdown`; medir quantos casos há
nos livros antes de tentar reinserir.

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

## "PARTE N:" separado do título da Parte

Numenera PDF 22: sai `**PARTE 2:**` (rótulo em negrito, `headings.is_label`) e,
na linha seguinte, `# PERSONAGENS`. O ideal seria `# PARTE 2: PERSONAGENS`.
**Proposta:** em `fix_heading_levels`, rótulo "PARTE/PART/CAPÍTULO + número:"
logo antes de um título `#` é juntado a ele. Conferir os outros livros.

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

## Tabelas desalinhadas pelo Docling

`warn_misaligned_tables` só avisa. Exemplos: Lista de Cifras do Numenera
(PDF 275–276: faltam os números 1–20, "49 50" numa célula), Índice do Livro de
Regras (PDF 5: entradas fundidas). Mesmo caminho da reconstrução pelas
coordenadas acima; nunca preencher valores ausentes por dedução.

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

- `ferramentas/conferir_notas.py` e `ver.py` dependem do vault do Obsidian
  (fora do escopo); apagar ou adaptar.

- O modo perfil não sugere `--limiar-fonte` automaticamente.
