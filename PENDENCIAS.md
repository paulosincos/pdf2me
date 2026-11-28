# Pendências do pdf2md

O que falta fazer. O que já foi implementado está descrito em
`PDF2MD.md` (§5); instruções para agentes em `AGENTS.md`. Cada item novo é
um passo (ou parâmetro de um passo) do pacote: ver `PDF2MD.md` §3.2.

## Resumo e ordem sugerida

| # | Item | Tipo |
|---|---|---|
| 1 | Figura sobre texto real transcrita pelo modelo, com perda de texto (Tormenta 20, Elfo) | **correção (fidelidade)** |
| 2 | Texto real recuperado de figura: linhas duplicadas e colunas grudadas (Tormenta 20 pág. 19) | **correção (fidelidade)** |
| 3 | Ilustrações reais faltando, sombras e marcadores de página salvos como imagem (Numenera 94–101) | correção |
| 4 | Títulos "Armas" e "Masmorras" saíram como imagem (Tormenta 20) | correção |
| 5 | Linha de tabela virou título sobre imagem: "Montante 5 shins" (Numenera PDF 97) | correção |
| 6 | "PARTE N:" em negrito separado do título da Parte (Numenera) | melhoria |
| 7 | Uniões de parágrafo recusadas pela trava do PDF (SWADE) | melhoria |
| 8 | Itens de lista com continuação em maiúscula | melhoria |
| 9 | Cabeçalhos corridos que variam por capítulo | melhoria |
| 10 | Casos ambíguos decididos pelo modelo | ideia |
| 11 | Reconstruir tabelas sem grade pelas coordenadas | melhoria (difícil) |
| 12 | Ordem de leitura do texto em volta de figuras | melhoria (difícil) |
| 13 | Imagens recuperadas na posição exata | melhoria |
| 14 | Quadros que não começam pelo título | limitação, sem solução definida |

Projeto separado, não iniciado: tradução com dicionário oficial
(`PLANO_TRADUCAO.md`).

## Como os achados de 2026-11-28 foram obtidos

Rodada de `python -m tests.excerpts` (modo `auto`, modelo `gemma:gen`) revisada
pelo usuário e pelo agente. As saídas estão em
`tests/runs/excerpts_20261128-174407/` (fora do git; se a pasta tiver sido
apagada, rode `tests.excerpts` de novo: os casos estão nos trechos padrão).
Todos os itens 1–6 vêm do protótipo (a migração é idêntica a ele); nenhum foi
introduzido pela migração. Antes de corrigir: reproduzir no trecho, medir a
regra nos outros trechos e, se mudar saídas de referência, regravar
`tests/golden/` (`tests.update_golden`) explicando em `PDF2MD.md` §9.

## A validar na próxima reconversão

- Deslocamento de quadros pelo modelo (§5.12): os 2 casos da rodada de
  2026-11-28 estavam certos; conferir mais casos nos `[REVISAR] quadro movido`
  de conversões completas (`saida_livros/`).
- Falha sem mensagem (Numenera PDF 22–30, uma vez, antes da migração): não
  repetiu na rodada de 2026-11-28. Se repetir, rodar sem filtrar a saída do
  console.

Confirmado na rodada de 2026-11-28 e retirado daqui: título "ARQUÉTIPOS DO
VELHO OESTE" inteiro (§5.22).

## Figura sobre texto real transcrita pelo modelo (perda de texto)

Achado na rodada de `tests.excerpts` em modo `auto` (2026-11-28), Tormenta 20
PDF 28 (página do Elfo). Comportamento herdado do protótipo (a migração é
idêntica a ele).

**Problema.** A ilustração do elfo cobre a coluna de texto; o Docling a trata
como figura e a figura vai ao modelo, cuja transcrição substitui a imagem. A
transcrição perdeu duas linhas e meia: o Markdown diz "Depois, por conta nado
foram escravizados pelos minotauros", o PDF diz "Depois, por conta de um
estratagema de Glórienn, antiga Deusa dos Elfos, os membros da raça que não
ficaram espalhados pelo Reinado foram escravizados…". O aviso `[REVISAR]
possível alucinação` (47% das palavras do OCR conferem) disparou certo.

**Causa provável.** Em `detect_title_banners`, o texto real da figura só é
recuperado quando menos da metade das linhas já foi exportada pelo Docling;
senão a figura segue para `handle_figures` → leitor de imagens → modelo. Isso
fere a regra combinada ("nunca misturar texto real com texto lido na imagem").

**Proposta.** Figura com texto real do PDF (≥ `min_real_letters`) nunca vai ao
modelo nem ao OCR para transcrição: vira desenho, e o texto que faltar no
Markdown sai do PDF (`format_real_text`). Medir antes nos trechos de teste
quantas figuras caem nesse caso; conferir que nenhum texto exportado duplica.

## Texto real recuperado de figura: duplicado e com colunas grudadas

Tormenta 20 PDF 25 (pág. 19), saída de `detect_title_banners` →
`format_real_text` (texto real do PDF dentro da caixa de uma figura).

- **Duplicado:** "Vallen e Drikka. Vallen e Drikka. Humanos são Humanos são os
  escolhidos os escolhidos dos deuses dos deuses". O próprio pypdf lê cada
  trecho duas vezes (`extract_text` da página traz a linha
  `'Vallen e Drikka. Vallen e Drikka. '`): o PDF desenha o texto em duas
  camadas (ex. contorno + preenchimento). **Proposta:** em `figure_lines`,
  descartar trecho idêntico na mesma posição (x, y com tolerância de ~1 pt) já
  lido; medir em outros livros que não some texto legítimo repetido.
- **Colunas grudadas:** saiu `- Broktar Hellpipes, anão bardo O povo mais
  numeroso em Arton, humanos são considerados…`. "Broktar Hellpipes, anão
  bardo" é a última linha de uma coluna (assinatura, encerra o assunto) e "O
  povo mais numeroso…" é o início da outra coluna, no topo da página. Não é
  `join_split_paragraphs` (B começa em maiúscula): é `format_real_text`, que só
  separa colunas em caixas largas (> 45% da página) e só abre parágrafo novo
  por recuo após pontuação, salto vertical ou linha em maiúsculas.
  **Proposta:** abrir parágrafo novo quando a próxima linha **sobe** na página
  (y menor que o da anterior: começou outra coluna) ou quando o x inicial muda
  mais que a largura de uma coluna; conferir nos outros textos recuperados.
- Observação do usuário (não é problema): Tormenta 20 pág. 152 — o texto que
  está dentro da imagem aparece também como texto. Aceito.

## Ilustrações reais faltando, sombras e marcadores de página como imagem

Numenera 94–101 (usuário, 2026-11-28): **apareceram sombras e não a imagem
real** de algumas ilustrações; e **alguns marcadores de página saíram como
imagem** (não todos). Também em outros trechos do Numenera.

Imagens salvas nesse trecho (`Numenera - Descoberta.p94-101_files/`):

| Arquivo | Tamanho | Uniformidade | Contraste | Pág. do livro |
|---|---|---|---|---|
| ilustracao_001 | 573×732 | 0,34 | 44,2 | 94 |
| ilustracao_002 | 276×550 | 0,41 | 54,1 | 95 |
| ilustracao_003 | 84×188 | 0,65 | 47,3 | 96 |
| ilustracao_004 | 76×186 | 0,58 | 52,0 | 96 |
| ilustracao_005 | 96×184 | 0,50 | 46,6 | 96 |
| ilustracao_006 | 314×317 | 0,56 | 85,7 | 98 |
| ilustracao_007 | 281×88 | 0,43 | 38,7 | 99 |
| ilustracao_008 | 1206×789 | 0,16 | 54,5 | 99 |
| ilustracao_009 | 176×177 | 0,14 | 62,3 | 100 |

**Primeiro passo:** abrir cada imagem, dizer qual é sombra, qual é marcador de
página e qual ilustração real faltou (comparar com o PDF). Hipóteses: (a) a
troca pela original (`handle_figures.match_embedded`, semelhança ≥ 0,45)
escolheu a camada de sombra em vez da ilustração; (b) o filtro de sombras de
`read_embedded_images` (uniformidade ≥ 0,95) não pega sombras com degradê;
(c) os marcadores de página do Numenera (arte com o número) passam pelos
filtros de ornamento porque se repetem em menos de `max_repeat_pages` / 
`repeat_ornament` páginas do trecho. Medir os valores das imagens boas × ruins
antes de mudar limites.

## Títulos "Armas" e "Masmorras" saíram como imagem

Tormenta 20 (usuário, 2026-11-28; provavelmente no trecho 145–152 e noutro
trecho): os títulos desenhados "Armas" e "Masmorras" ficaram só como imagem,
sem o título em texto. **Investigar** em `detect_title_banners`: há texto real
do PDF na caixa da figura? (se sim, por que não virou título: comprimento,
pontuação, "já exportado"?) Se não há, o OCR leu? E sem marcador (o Tormenta
não tem), a faixa precisa repetir 3+ vezes ou ter proporção ≥ 2,5:1
(`min_repeats`, `min_aspect_without_bookmark`) — títulos únicos de capítulo
caem fora. Pode precisar de outro sinal (ex.: área ≥ `chapter_area`, ou texto
real com fonte de título).

## Linha de tabela virou título sobre imagem

Numenera PDF 97: `detect_title_banners` gerou "título sobre imagem, texto do PDF
'## Montante 5 shins'", depois `fix_heading_levels` o pôs em `#####`
(`[REVISAR] título sem marcador, nível relativo`). É uma linha de tabela de
equipamento (item + preço) dentro da caixa de uma figura. **Proposta:**
recusar como título de faixa o texto que `headings.is_fake_heading` recusa, ou
que termina em preço/número ("5 shins", "$400"); conferir nos outros trechos.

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

- Bug anotado na migração: `insert_missing_headings` falha (`min()` de lista
  vazia) se nenhuma página do Markdown tiver número de página.
- `ferramentas/conferir_notas.py` e `ver.py` dependem do vault do Obsidian
  (fora do escopo); apagar ou adaptar.

- O modo perfil não sugere `--limiar-fonte` automaticamente.
