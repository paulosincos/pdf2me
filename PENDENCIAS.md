# Pendências do converter_v2.py

Ideias combinadas e problemas conhecidos, para retomar depois. Contexto e
regras atuais: `CONVERTER_V2.md`. Instruções para agentes: `AGENTS.md`.

Sugestão de ordem (menor risco, maior ganho primeiro): modo perfil + offset
automático → remoção de marca d'água → deslocamento de quadros → demais.

## Resumo

| Item | Tipo | Situação |
|---|---|---|
| Offset automático | recurso | combinado, não iniciado |
| Modo perfil | recurso | combinado, não iniciado |
| Remoção de marcas d'água / cabeçalhos corridos | recurso | combinado, não iniciado |
| Deslocamento de quadros com o modelo | recurso | ideia do usuário, não iniciado |
| Casos ambíguos decididos pelo modelo | ideia | a discutir |
| Quadros que não começam pelo título | limitação | conhecida, sem solução definida |
| Tabelas desalinhadas pelo Docling | limitação | só avisadas no relatório |
| Imagens recuperadas na posição exata | melhoria | a discutir |
| Falha sem mensagem numa conversão | investigar | ocorreu uma vez |
| Conversão de um livro inteiro | validação | ainda não feita |
| `pdf2md.bat` para o v2 e commit | manutenção | aguardando o usuário |
| Limites ajustáveis por linha de comando | melhoria | opcional |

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
