# Pendências do converter_v2.py

Ideias combinadas e problemas conhecidos, para retomar depois. Contexto e
regras atuais: `CONVERTER_V2.md`. Instruções para agentes: `AGENTS.md`.

Sugestão de ordem para o que resta: conferir os relatórios das conversões
completas (`saida_livros/`) → cabeçalhos variáveis por capítulo → errata do
PDF → casos ambíguos pelo modelo → demais.

## Resumo

| Item | Tipo | Situação |
|---|---|---|
| Offset automático | recurso | **feito** 2026-11-28 (`auto`, CONVERTER_V2 §4.9) |
| Modo perfil | recurso | **feito** 2026-11-28 (`--perfil`, §4.11) |
| Remoção de marcas d'água / cabeçalhos corridos | recurso | **feito** 2026-11-28 (§4.10); falta o padrão "CAPÍTULO X" variável |
| Deslocamento de quadros com o modelo | recurso | **feito** 2026-11-28 (§4.12); validar em mais casos reais |
| Casos ambíguos decididos pelo modelo | ideia | a discutir |
| Quadros que não começam pelo título | limitação | conhecida, sem solução definida |
| Tabelas desalinhadas pelo Docling | limitação | só avisadas no relatório |
| Imagens recuperadas na posição exata | melhoria | a discutir |
| Falha sem mensagem numa conversão | investigar | mitigado: novas tentativas no Ollama (§4.13) |
| Conversão de um livro inteiro | validação | **feita** 2026-11-28: Compêndio, Livro de Regras, Savage Worlds em `saida_livros/` |
| Anotações de errata do PDF no texto | limitação | nova; ver seção abaixo |
| `pdf2md.bat` para o v2 e commit | manutenção | aguardando o usuário |
| Limites ajustáveis por linha de comando | melhoria | **feito** 2026-11-28 (`--config=arquivo.json`) |
| Títulos sobre imagem e texto engolido por figura | correção | **feito** 2026-11-28 (§4.14, §4.15) |
| `--imagens=auto\|ocr\|modelo` | recurso | **feito** 2026-11-28 (§4.15) |
| Tradução de Markdown com dicionário oficial | projeto novo | **planejado**: ver `PLANO_TRADUCAO.md` |
| Caracteres estranhos, abas laterais, parágrafos partidos, ornamentos de quadro, aviso de tabela não reconhecida | correção | **feito** 2026-11-28 (CONVERTER_V2 §4.16–4.20) |
| Reconstruir tabelas sem grade pelas coordenadas | melhoria | **pendente**: ver seção abaixo |
| Ordem de leitura do texto em volta de figuras | melhoria | **pendente**: ver seção abaixo |
| Uniões de parágrafo recusadas pela trava do PDF (SWADE) | melhoria | **pendente**: ver seção abaixo |
| Itens de lista partidos em dois "- " | melhoria | **feito** 2026-11-28 (§4.21), só continuação em minúscula; ver seção abaixo |
| Título "ARQUÉTIPOS DO" truncado (Livro de Regras PDF 19) | correção | **feito** 2026-11-28 (§4.22); validar na próxima reconversão |

## Offset automático (`--offset=auto`)

Descobrir sozinho a diferença entre a página do PDF e a página impressa do livro.

- Amostrar páginas espalhadas pelo PDF (ex.: a cada ~10% do livro, ignorando as primeiras).
- Em cada uma, procurar uma linha que contenha só um número de 1 a 3 dígitos (número impresso no rodapé/cabeçalho).
- Calcular `página do PDF - número impresso` e usar a diferença mais frequente.
- Cuidados:
  - Descartar números que não são de página (ex.: "CAPÍTULO 1", títulos com números).
  - Avisar se a diferença mudar ao longo do livro (encartes, mapas ou páginas sem número no meio); nesse caso, talvez usar offsets por trecho.
- Validado à mão no Tormenta 20: diferença 6 em 7 pontos (PDF 30, 40, 60, 100, 200, 300 e 400).

## Modo perfil (`--perfil`)

Antes de converter, analisar o PDF (só com pypdf, rápido, sem Docling nem Ollama) e mostrar um resumo para decidir os parâmetros. É o levantamento que fizemos à mão em cada livro novo.

- Páginas, tamanho do arquivo.
- Marcadores: quantidade, níveis, amostra da árvore; quantos entre colchetes (quadros); nível base detectado (ex.: Partes acima de Capítulos no Numenera).
- Offset estimado (usa o `--offset=auto`) e se ele é estável ao longo do livro.
- Fontes: fonte do corpo, famílias diferentes usadas em títulos/quadros, tamanhos de título candidatos e o nível que cada um receberia (modo sem marcadores).
- Imagens: quantas por página, fundos de página inteira, imagens repetidas (tarjas/molduras), páginas sem texto.
- Possíveis marcas d'água/cabeçalhos corridos (linhas repetidas em muitas páginas).
- Sugestão final: comando de conversão com offset e opções recomendadas (ex.: `--limiar-fonte`), e trechos de páginas bons para um teste rápido com `--paginas` (que tenham tabelas, quadros e ilustrações).
- Opcional: gravar o perfil num arquivo `<nome>.perfil.txt`.

## Remoção de marcas d'água e cabeçalhos/rodapés corridos

Alguns PDFs trazem texto repetido em quase todas as páginas, que entra no Markdown como se fosse conteúdo. Exemplo: no Tormenta 20, a marca d'água com nome e e-mail do comprador aparece no meio do texto, além dos cabeçalhos corridos ("Capítulo Um", "Capítulo Quatro"...).

- Contar, no Markdown já dividido por página, as linhas curtas (até ~80 caracteres) que se repetem idênticas (após normalizar) em muitas páginas, por exemplo em 20% ou mais delas.
- Removê-las e registrar no relatório o texto removido e em quantas páginas apareceu, para revisão.
- Cuidados:
  - Não remover títulos legítimos que se repetem ("Habilidades de Raça", "Modificadores", "Habilidades Especiais:"): exigir que a linha não seja título/rótulo, ou que apareça numa fração bem maior das páginas.
  - Cabeçalhos corridos com número de capítulo variam ("Capítulo Um", "Capítulo Dois"): tratar como um padrão, não como linha idêntica.
  - Opcional: usar também a posição no PDF (texto sempre no mesmo lugar da página), que o pypdf fornece.
- Dado pessoal: a marca d'água contém nome e e-mail; removê-la também evita espalhar esses dados pelas notas.

## Deslocamento de quadros flutuantes usando o modelo

Hoje os quadros são só marcados (callout `> [!note]`) no lugar onde o Docling os leu, às vezes no meio de uma frase do texto principal. Ideia para movê-los com segurança:

- Só considerar quando o parágrafo **antes** do quadro termina sem pontuação final e o parágrafo **depois** começa com minúscula (sintoma de frase partida). Isso reduz as chamadas ao Ollama, que roda com paralelismo 1.
- Perguntar ao modelo de visão/texto (o mesmo da leitura de imagens, `gemma:gen`) se "…fim do parágrafo A" + "início do parágrafo B…" formam uma frase contínua. Resposta SIM/NÃO.
- SIM: unir A+B e mover o callout para depois do parágrafo unido, registrando como `[REVISAR]` no relatório.
- NÃO ou dúvida: não mexer.
- Risco principal a evitar: mover texto principal tomado por quadro (falso positivo), o que bagunçaria a ordem de leitura sem chamar atenção.

## Casos ambíguos decididos pelo modelo

Generalização da ideia acima: em vez de criar uma regra nova para cada caso
ambíguo, mandar ao modelo local só os itens que o script já marca como
`[REVISAR]` e que têm resposta curta (ex.: "este texto é título de seção ou
nome de tabela?", "esta imagem é conteúdo ou fundo decorativo?"). Manter a
decisão conservadora quando a resposta for duvidosa e registrar no relatório.
Custo: tempo (Ollama com paralelismo 1); limitar o número de consultas.

## Quadros que não começam pelo título

A regra conservadora exige que o primeiro item do grupo seja o título do
quadro. Quadros cujo título é lido depois do primeiro parágrafo, ou que não
têm título, não são detectados (ex.: "Criando Outras Perícias", Savage Worlds
PDF 38). Possível caminho: aceitar título em qualquer posição se todo o resto
do grupo for contínuo e estiver dentro da mesma imagem de fundo; medir falsos
positivos no Tormenta 20 (página do Elfo, PDF 28) antes de adotar.

## Tabelas desalinhadas pelo Docling

`avisar_tabelas_suspeitas` só avisa. Exemplos: Lista de Cifras do Numenera
(PDF 275–276: faltam os números 1–20, "49 50" numa célula), Índice do Livro de
Regras de Deadlands (PDF 5: entradas fundidas). Ideia: reconstruir a tabela a
partir do texto da página no pypdf (que tem a ordem e a posição de cada
trecho) em vez da estrutura do Docling; nunca preencher valores ausentes por
dedução. Também ficam de fora tabelas de várias colunas que o Docling
desmonta em listas (ex.: veículos do Livro de Regras).

## Imagens recuperadas na posição exata

Hoje, imagens que o Docling não detectou e foram recuperadas do PDF vão para
o fim do bloco da página. A posição vertical da imagem (pypdf) e a dos itens
de texto (Docling `prov.bbox`) permitiriam inseri-las entre os parágrafos
certos.

## Falha sem mensagem numa conversão

Numenera, PDF 22–30, falhou uma vez sem gerar saída nem traceback visível (a
saída do console estava filtrada) e funcionou na repetição. Suspeita:
instabilidade momentânea do Ollama. Se repetir: rodar sem filtrar a saída e,
se for o Ollama, adicionar novas tentativas com espera em
`consultar_ollama_imagem`.

## Conversão de um livro inteiro

Todos os testes do v2 foram em trechos de 4 a 24 páginas. Falta converter pelo
menos um livro completo (sugestão: Hell on the High Plains, que tem referência
antiga em `Deadlands - Hell on the High Plains.md`) e comparar com o resultado
antigo. Em livro inteiro, imagens repetidas (fundos, tarjas) caem no filtro de
repetição, o que pode mudar os números.

## `pdf2md.bat` e commit

- O `pdf2md.bat` ainda chama o `converter.py`. Decidir se aponta para o v2 ou
  se cria um `pdf2md_v2.bat`.
- Commitar `converter_v2.py`, `CONVERTER_V2.md`, `PENDENCIAS.md`, `AGENTS.md`
  e `CLAUDE.md` quando o usuário pedir.

## Limites ajustáveis por linha de comando

Os limites de imagens e quadros (`MIN_LADO_PX`, `SEMELHANCA_MINIMA`,
`MIN_CARACTERES_QUADRO`, contraste 18, uniformidade 0,95/0,45...) são
constantes no código; só `--limiar-fonte` e `--modelo` têm opção. Se algum
livro exigir ajuste frequente, expor como opção ou ler de um arquivo de
configuração por livro (que o modo perfil poderia sugerir).

## Feito em 2026-11-28 (detalhes em CONVERTER_V2.md §4.9–4.13)

- `auto` / `--offset=auto`; `--perfil [--salvar]`; remoção de marca d'água e
  cabeçalho corrido (`--manter-repetidos` desliga); deslocamento de quadros
  pelo modelo (`--sem-mover-quadros` desliga); novas tentativas no Ollama;
  `--config=arquivo.json`.
- O que ainda falta nesses itens:
  - Cabeçalhos corridos que variam por capítulo ("CAPÍTULO UM/DOIS", nome do
    capítulo no topo) — tratar "capítulo + palavra" como um padrão só e exigir
    a mesma altura; medir no Tormenta 20 antes.
  - Deslocamento de quadros: só testado com casos sintéticos e nas conversões
    completas de 2026-11-28 (ver relatórios em `saida_livros/`); conferir os
    `[REVISAR] quadro movido` desses relatórios.
  - Modo perfil não sugere `--limiar-fonte` automaticamente.

## Anotações de errata do PDF no texto

O Compêndio traz comentários de errata (ex.: "* Errata: Novato", "* Errata:
após a criação", págs. 21 e 54) que o Docling exporta como parágrafos soltos,
às vezes grudados ao texto. Ideia: ler as anotações pelo pypdf (`/Annots`) e
marcá-las como callout `> [!warning] Errata` em vez de texto corrido; ou
removê-las e listá-las no relatório. Decidir com o usuário.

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

## Itens de lista partidos em dois "- "

Na lista de habilidades das criaturas, a continuação de um item às vezes vira
outro item ("- Invulnerabilidade Limitada: Um" + "- homem-rato…", Livro de
Regras; "- Destemido: Imune a Medo e" + "- Intimidar."). Ideia: juntar o item que
termina sem pontuação com o seguinte, se este começa com minúscula ou não tem o
padrão "Nome: descrição". Usar a mesma trava do PDF da §4.18.

**Feito (2026-11-28)** só para continuação em minúscula (CONVERTER_V2 §4.21).
Falta: continuação em maiúscula ("- Destemido: Imune a Medo e" + "- Intimidar.",
23 casos no Livro de Regras). Não unir só por "sem Nome:": "…ou" + "Escolher uma
Vantagem" são opções. Ideia: exigir que o 1º item tenha o padrão "Nome:" e o 2º
seja curto, sem ":" e terminado em ponto; medir os falsos positivos antes.

## Título "ARQUÉTIPOS DO" truncado

**Feito (2026-11-28)**, CONVERTER_V2 §4.22. A causa não era a aba lateral: a caixa
da figura cobria só a 1ª linha do título ("ARQUÉTIPOS DO", y=557; "VELHO OESTE"
em y=541, fora). Como o título inteiro já tinha sido exportado pelo Docling, o
pedaço agora é ignorado. Só será visível numa reconversão (o caminho do Docling
não passa pela regressão `--so-pos`).

