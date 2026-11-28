# Pendências do converter_v2.py

O que falta fazer. O que já foi implementado está descrito em
`CONVERTER_V2.md` (§4); instruções para agentes em `AGENTS.md`.

## Resumo e ordem sugerida

| # | Item | Tipo |
|---|---|---|
| 1 | Uniões de parágrafo recusadas pela trava do PDF (SWADE) | melhoria |
| 2 | Itens de lista com continuação em maiúscula | melhoria |
| 3 | Cabeçalhos corridos que variam por capítulo | melhoria |
| 4 | Anotações de errata do PDF no texto | limitação (decidir com o usuário) |
| 5 | Casos ambíguos decididos pelo modelo | ideia |
| 6 | Reconstruir tabelas sem grade pelas coordenadas | melhoria (difícil) |
| 7 | Ordem de leitura do texto em volta de figuras | melhoria (difícil) |
| 8 | Imagens recuperadas na posição exata | melhoria |
| 9 | Quadros que não começam pelo título | limitação, sem solução definida |

Projeto separado, não iniciado: tradução com dicionário oficial
(`PLANO_TRADUCAO.md`).

## A validar na próxima reconversão

- Título "ARQUÉTIPOS DO" (Livro de Regras PDF 19, §4.22): só aparece numa
  reconversão, porque o caminho do Docling não passa pela regressão `--so-pos`.
- Deslocamento de quadros pelo modelo (§4.12): conferir os
  `[REVISAR] quadro movido` dos relatórios em `saida_livros/`.
- Falha sem mensagem (Numenera PDF 22–30, uma vez): mitigada com novas
  tentativas no Ollama (§4.13). Se repetir, rodar sem filtrar a saída do console.

## Reconstruir tabelas sem grade pelas coordenadas do PDF

Situação: hoje só há o **aviso** `[REVISAR] possível tabela não reconhecida`
(CONVERTER_V2 §4.19). Discutido com o usuário em 2026-11-28; ficou para depois por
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

1. Partir das páginas avisadas por `avisar_tabelas_nao_reconhecidas`.
2. Pelo pypdf (`visitor_text`), pegar palavras com x/y. Delimitar a região da
   tabela: do cabeçalho de colunas (linha com `COLUNAS_TABELA`) até a próxima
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
recusa juntar os pedaços fora de ordem; CONVERTER_V2 §4.18).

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

A §4.21 só une a continuação em minúscula. Falta o caso "- Destemido: Imune a
Medo e" + "- Intimidar." (23 casos no Livro de Regras). Não unir só por "sem
Nome:": "…ou" + "Escolher uma Vantagem" são opções diferentes. Ideia: exigir
que o 1º item tenha o padrão "Nome:" e o 2º seja curto, sem ":" e terminado em
ponto; medir os falsos positivos antes. Usar a mesma trava do PDF.

## Cabeçalhos corridos que variam por capítulo

"CAPÍTULO UM", "CAPÍTULO DOIS" no Tormenta 20 (~12% das páginas cada) não
atingem o limite de 35% da §4.10; idem nomes de capítulo no cabeçalho. Ideia:
tratar "capítulo + palavra" como um padrão só e exigir a mesma altura na
página; medir no Tormenta 20 antes. Nunca repetir a marca d'água no relatório
(dados pessoais).

## Anotações de errata do PDF no texto

O Compêndio traz comentários de errata (ex.: "* Errata: Novato", "* Errata:
após a criação", págs. 21 e 54) que o Docling exporta como parágrafos soltos,
às vezes grudados ao texto. Ideia: ler as anotações pelo pypdf (`/Annots`) e
marcá-las como callout `> [!warning] Errata` em vez de texto corrido; ou
removê-las e listá-las no relatório. Decidir com o usuário.

## Casos ambíguos decididos pelo modelo

Em vez de criar uma regra nova para cada caso ambíguo, mandar ao modelo local
só os itens que o script já marca como `[REVISAR]` e que têm resposta curta
(ex.: "este texto é título de seção ou nome de tabela?", "esta imagem é
conteúdo ou fundo decorativo?"). Manter a decisão conservadora quando a
resposta for duvidosa e registrar no relatório. Custo: tempo (Ollama com
paralelismo 1); limitar o número de consultas.

## Tabelas desalinhadas pelo Docling

`avisar_tabelas_suspeitas` só avisa. Exemplos: Lista de Cifras do Numenera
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

- O modo perfil não sugere `--limiar-fonte` automaticamente.
