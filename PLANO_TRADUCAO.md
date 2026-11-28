# Plano: tradução de Markdown com dicionário oficial

Situação: **planejado, não iniciado** (discutido em 2026-11-28).

**Objetivo.** O script recebe um Markdown já extraído pelo pacote `pdf2md` e gera
uma cópia traduzida, por exemplo de inglês para português. A tradução é feita com o
modelo local do Ollama (`gemma:gen`) e usa um dicionário com as traduções oficiais
dos termos do jogo, extraído dos livros que existem nos dois idiomas.

Há duas peças, desenvolvidas nesta ordem:

1. `extrair_glossario.py`: gera o dicionário estático a partir de pares de livros.
2. `traduzir_md.py`: traduz o Markdown bloco a bloco, usando o dicionário.

## 0. Origem da ideia e decisões (resumo da discussão)

**Ideia original do usuário:**
- traduzir com o `gemma` local, enviando bloco por bloco: parágrafo por
  parágrafo, título por título e termo por termo nas tabelas;
- gerar de forma estática um dicionário com as traduções oficiais, a partir dos
  livros que existem nos dois idiomas, e enviá-lo junto ao modelo.

**Ajustes recomendados e aceitos:**

| Decisão | Motivo |
|---|---|
| O bloco leva junto o título da seção e o bloco anterior já traduzido, só como contexto (§2.1) | Sem contexto, o modelo perde o gênero de "it/they", os termos definidos antes e o tom da seção |
| A tabela vai inteira, em JSON, e não termo a termo (§2.1) | Garante a mesma tradução para o mesmo termo dentro da tabela; números e dados nem passam pelo modelo |
| O Markdown é protegido com marcadores provisórios (§2.2) | Estragar a formatação é o defeito mais comum dos modelos pequenos |
| Vai para o modelo só a parte do dicionário que aparece no bloco (§2.3) | Um dicionário inteiro, com milhares de linhas, piora o resultado de um modelo de 12B |
| A tradução é conferida automaticamente e gera relatório `[REVISAR]` (§2.5) | É o mesmo princípio do conversor: nada muda em silêncio, e o "anti-resumo" é o mesmo das skills do vault |
| Os livros paralelos servem também de teste (§3) | Permite escolher o modelo e o prompt por números, e não por impressão |
| O alinhamento entre os livros tolera diferenças (§1.1–1.2) | Observação do usuário: são edições de editoras e países diferentes, parecidas mas não idênticas |
| Cache por bloco (§2.6) | Uma execução interrompida continua de onde parou, e uma mudança no dicionário só refaz os blocos afetados |

---

## 1. Extrator do dicionário (`extrair_glossario.py`)

### 1.1 Premissa importante: os livros não são a mesma edição

Os livros em cada idioma são de editoras e países diferentes, por exemplo a
Pinnacle (EUA) e a RetroPunk (Brasil). O conteúdo tende a ser o mesmo, mas há
diferenças:

- seções, quadros, exemplos ou ilustrações a mais ou a menos;
- ordem um pouco diferente;
- paginação diferente, com o deslocamento mudando ao longo do livro;
- revisões ou erratas aplicadas em só uma das edições, como "$500" e "100 moedas";
- capítulos ou tabelas reorganizados.

Por isso, **nunca alinhar só pela página ou só pela posição**. O alinhamento
precisa tolerar inserções, remoções e trocas, e cada par precisa ter uma medida
de confiança.

### 1.2 Estratégia de alinhamento (robusta a diferenças)

1. **Âncoras.** Primeiro, achar os pontos em comum que não dependem de idioma:
   - números e dados (`d6`, `+2`, `2d6`, `Aparar 5`);
   - nomes próprios, como cidades e personagens;
   - valores de tabelas, como preços, pesos e dano.

   Os trechos entre duas âncoras confiáveis podem ser comparados entre si.
2. **Sequências de títulos** (marcadores do PDF e cabeçalhos do Markdown):
   alinhar as duas listas com um alinhamento de sequência que admite saltos (o
   Needleman-Wunsch ou o `difflib.SequenceMatcher`). Para medir se dois títulos
   correspondem, usar:
   - a posição relativa no livro, tolerando a deriva de páginas;
   - o nível do título;
   - as âncoras em comum no texto logo abaixo;
   - o tamanho da seção.

   Um título sem par é registrado como "sem correspondente", e não forçado a um
   par.
3. **Listas fechadas** (Vantagens, Complicações, Poderes, Perícias): alinhar
   dentro do mesmo capítulo. Ajudam:
   - o requisito em comum (`Novato`, `Agilidade d8+`);
   - o custo em Pontos de Poder;
   - a ordem alfabética, que muda com o idioma, então serve só como apoio.
4. **Índice remissivo**: usar como apoio, nunca como fonte única, porque a
   paginação difere.
5. **Tabelas e blocos de estatísticas**: alinhar célula a célula apenas quando a
   estrutura e os valores numéricos coincidirem.
6. **Termos dentro do texto**: o modelo propõe pares a partir de parágrafos já
   alinhados. Esses pares sempre entram como `proposto`.

### 1.3 Formato do dicionário (`glossario/<sistema>.tsv`)

| coluna | conteúdo |
|---|---|
| `en` | termo original, por exemplo `Edge` |
| `pt` | tradução oficial, por exemplo `Vantagem` |
| `variantes` | plurais e flexões: `Edges` -> `Vantagens` |
| `classe` | vantagem, complicação, poder, perícia, título, regra, nome… |
| `genero` | f/m, para concordância |
| `status` | `oficial` (alinhamento de alta confiança), `revisado` (aprovado pelo usuário), `proposto` (precisa de revisão), `divergente` (as edições diferem) |
| `confianca` | 0–1 |
| `fonte` | livro EN e página, livro PT e página |

- **Lista de não traduzir:** os termos temáticos ("hombre", "hombres", "diñero",
  "caballero"), nomes próprios e nomes de produto ("Deadlands", "Savage Worlds").
- **Mesmo termo com traduções diferentes** em pontos diferentes do livro: o termo
  é marcado `divergente`, todas as opções ficam registradas e ninguém escolhe
  sozinho.
- **Relatório** (`.relatorio.txt`): pares de baixa confiança, títulos sem
  correspondente e divergências, para revisão.

### 1.4 Reaproveitar do pacote `pdf2md`

- `pdf/bookmarks.read_bookmarks`, `text.similar`, `text.normalize` e `text.compact`.
- `pdf/offset.estimate_offset`, aplicado aqui como deriva local e não como valor global.
- A tradução cabe no próprio pacote: motor `markdown` + passos `post` novos
  (proteção do Markdown, tradução por bloco, conferências), com parâmetros na
  config; o cliente `vision/ollama.py` já existe.
- O Markdown dos livros já convertido em `saida_livros/`.

---

## 2. Tradutor (`traduzir_md.py`)

### 2.1 Blocos

- **Unidade de tradução:** um parágrafo, ou vários parágrafos curtos juntos, até
  umas 300 palavras.
- **Contexto só para leitura:** junto com o bloco vão o título da seção e o bloco
  anterior já traduzido. O modelo traduz **somente** o trecho marcado.
- **Títulos:** vão para o modelo em lote, junto com o dicionário.
- **Tabelas:** a tabela inteira vai de uma vez, em JSON (lista de células), para
  os termos saírem iguais. Células só com números ou dados não vão para o modelo.
- **Callouts (quadros):** o título e o corpo são tratados como blocos separados, e
  a marcação `> [!note]` é preservada.

### 2.2 Proteção do Markdown

O modelo recebe só texto. Antes de enviar, o que não pode mudar é trocado por
marcadores provisórios (`⟦1⟧`, `⟦2⟧`…):

- os marcadores de página (`` `📄 Pág. N` ``);
- imagens, links e wikilinks;
- `**`, `*` e `` ` ``;
- tags e marcações de quadro.

Ao montar o arquivo, os marcadores voltam ao lugar. Se algum sumir ou aparecer
duplicado, o bloco é traduzido de novo; se falhar de novo, entra no relatório
como `[REVISAR]`.

### 2.3 Dicionário por bloco

- Procurar no bloco os termos do dicionário, considerando plurais, variantes e
  maiúsculas.
- Enviar ao modelo **só os termos encontrados**, porque o dicionário inteiro
  atrapalha um modelo de 12B. Entram os termos `oficial`, `revisado` e os de não
  traduzir. Os `proposto` só entram com uma opção de linha de comando.

### 2.4 Prompt e modelo

- Temperatura 0, prompt em português.
- Regras de estilo:
  - escrever em pt-BR, tratando o leitor por "você";
  - manter as maiúsculas dos termos de jogo como no original;
  - não resumir e não acrescentar nada;
  - manter os termos de não traduzir;
  - opcionalmente, seguir a linguagem inclusiva das edições da RetroPunk
    ("personagem", "quem mestra", "Mestre" para todas as pessoas).
- Usar `_chamar_ollama`, com as novas tentativas, e o modelo configurável por
  `--modelo=`.

### 2.5 Conferência automática (por bloco)

1. Cada termo do dicionário presente no original saiu com a tradução oficial? Se
   não saiu, tenta de novo uma vez; se continuar errado, `[REVISAR]`.
2. Números, dados e modificadores são idênticos nas duas versões.
3. Não sobrou inglês, verificado por palavras comuns como "the", "of", "and" e
   "with".
4. O tamanho da tradução fica entre 0,9 e 1,4 vezes o do original, para
   pegar resumos e omissões (é o "anti-resumo" das skills).
5. Os marcadores provisórios estão todos presentes (§2.2).

### 2.6 Prática

- **Cache por bloco**, guardado em `.cache_traducao/` e identificado pelo hash do
  texto, do dicionário e do modelo. Uma execução interrompida continua de onde
  parou, e uma mudança no dicionário só refaz os blocos afetados.
- **Saída:** `<nome>.pt.md` e `<nome>.pt.relatorio.txt`, mais opcionalmente
  `<nome>.lado-a-lado.md` para revisão.
- **Opções previstas:**
  - `--de=en --para=pt`;
  - `--glossario=arq.tsv`;
  - `--model`;
  - `--pages` (só o trecho entre os marcadores de página);
  - `--incluir-propostos`;
  - `--sem-cache`.

---

## 3. Avaliação (antes de confiar na tradução)

Os livros paralelos também servem de **conjunto de teste**:

- Traduzir um capítulo do livro EN e comparar com o mesmo capítulo do livro PT
  oficial.
- Métricas:
  - acerto do dicionário (% dos termos com a tradução oficial);
  - chrF ou semelhança com o texto oficial (`difflib`, sem dependências novas);
  - quantidade de `[REVISAR]`.
- Como as edições diferem (§1.1), comparar só trechos alinhados com alta
  confiança.
- Usar a avaliação para comparar `gemma:gen`, `qwen:gen` e outros modelos, e
  variações do prompt.

## 4. Ordem de execução

1. Pré-requisito: os livros EN em PDF ou já convertidos para Markdown pelo
   pacote `pdf2md`.
2. `extrair_glossario.py`:
   1. títulos e marcadores;
   2. listas fechadas;
   3. tabelas;
   4. termos no texto (propostos).

   Revisão do TSV pelo usuário.
3. `traduzir_md.py`:
   1. blocos e proteção do Markdown;
   2. dicionário por bloco;
   3. conferências;
   4. cache.
4. Avaliação num capítulo (§3) e ajuste de modelo e prompt.
5. Documentar em `PDF2MD.md`, ou num guia próprio, e criar testes em
   `tests/`.

## 5. Questões em aberto

- Quais pares de livros EN/PT estão disponíveis? (SWADE core, Deadlands core,
  Compêndio…)
- O dicionário deve ser por sistema (SWADE), por cenário (Deadlands) ou em
  camadas, com o cenário sobrescrevendo o sistema?
- A linguagem inclusiva da RetroPunk deve ser seguida sempre ou ficar como
  opção?
