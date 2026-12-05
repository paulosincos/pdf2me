# Instruções para agentes

Ponto de entrada para um agente (Claude Code ou outro) que vai continuar este
projeto sem o histórico das conversas anteriores. Leia-o inteiro; depois leia o
`README.md` (uso, arquitetura, regras de cada passo, decisões e roadmap).

## O que é este projeto

Conversão de livros de RPG em PDF para Markdown, e tradução EN→PT com um
glossário oficial. O Markdown gerado é lido no **Obsidian** (por isso callouts
`> [!note]`, pasta de imagens `<nome>_files`, marcador `` `📄 Pág. X` ``). Os
livros são consultados como fonte de regras, então a **fidelidade ao livro**
importa mais que a aparência: nunca inventar texto, valores ou títulos. O
projeto se limita à conversão e à tradução; o vault do Obsidian onde os
Markdowns são usados está fora do escopo.

| Caminho | Papel |
|---|---|
| `pdf2md/` | O pacote. Código, mensagens, relatórios e prompts em **inglês**; só as palavras que casam com o texto dos livros e o que vai para o Markdown (`📄 Pág. X`, texto alternativo das imagens) ficam em português |
| `configs/default.json` | Ordem e parâmetros padrão dos passos (`configs/translate.json`: tradução) |
| `README.md` | Documentação única (em inglês): uso, arquitetura, configuração, regras de cada passo, testes, limitações, decisões e roadmap |
| `glossary/` | `pairs.json` (pares de livros EN/PT) e `glossary.tsv` (glossário único); fora do git |
| `.translation_cache/` | cache da tradução por segmento; fora do git |
| `tests/` | Testes; `tests/reference/` e `tests/golden/` são texto de livros, fora do git |
| `sample_pdfs/` | PDFs de teste (fora do git: direitos autorais); tabela no `README.md`, "Test books" |
| `pdf2md.bat` | `venv\Scripts\python.exe -m pdf2md` de qualquer pasta |
| `tools/` | `pdfgrep.py` (busca no texto do PDF), `run_books.sh [pasta]` (converte os livros de referência, um de cada vez), `evaluate_translation.py` (tradução × edição oficial), `measure_images.py` (pré-triagem de imagens × triagem manual) |
| `prompts/review-conversion/` | Prompts do usuário (em inglês) para revisão **manual/assistida** de um Markdown já convertido; não são usados pelo pacote |
| `prompts/review-translation/` | Prompt do usuário (em inglês) para revisão **manual/assistida** de uma tradução contra o original e o glossário; não é usado pelo pacote |
| `book_outputs/` | Conversões completas e traduções, fora do git |

Cuidados com o que está fora do git:

- As conversões em `book_outputs/2026-11-29/` foram corrigidas à mão: **uma
  reconversão desfaz as correções**. Compare antes de substituir.
- Os pontos de retomada do Docling dos trechos de teste ficam em
  `tests/runs/ckpt/`: rodam os passos de novo sem converter.
- Rodar o comando `glossary` regrava `glossary/glossary.tsv` (ver README,
  "Glossary"): faça uma cópia antes.
- `<nome>.image-decisions.json` e `<nome>_review/` ao lado de uma conversão
  guardam a revisão de imagens feita pelo usuário: nunca apagar.
- A triagem manual de imagens dos seis livros (rótulos) está em
  `tests/reference/images/labels.csv`; a origem é a pasta do usuário
  `C:\Users\paulo\Deadlands - Triagem de Imagens\` (não apagar, não varrer em
  volta).

## Como o usuário prefere trabalhar

- Responder em **português brasileiro**.
- **Conservador**: na dúvida, não alterar o conteúdo; marcar `[REVIEW]` no
  relatório. Errar "para menos" (não detectar) é aceitável; errar "para mais"
  (alterar texto certo) não é.
- Toda regra nova deve ser **medida em casos reais** antes de virar limite
  (ex.: abrir a imagem, comparar valores de casos bons × ruins), virar
  **parâmetro do passo** (nunca constante solta, com o valor medido na
  docstring) e passar pelos testes. Se ela mudar uma saída de referência de
  propósito, regravar com `python -m tests.update_golden` e dizer o motivo na
  mensagem do commit.
- Antes de implementar algo grande ou arriscado, apresentar a análise e
  esperar o "implemente". Ideias para depois vão para o Roadmap do `README.md`.
- Item concluído sai do Roadmap; o passo entra na tabela de passos e em "Step
  rules" do `README.md`; uma escolha feita vira uma linha em "Decisions".
- A documentação descreve o estado atual: sem datas, sem histórico de versões
  e sem medições de rodadas. Histórico fica no git.
- Commit só quando o usuário pedir.
- O usuário pode anexar PDFs novos para teste: rodar `profile` antes de
  converter.

## Ambiente e armadilhas conhecidas

- Windows 11, projeto em `C:\dev\pdf2md`. Python da venv:
  `C:\dev\pdf2md\venv\Scripts\python.exe` (Python 3.12, docling, pypdf,
  rapidocr + onnxruntime, coverage). O Python do sistema **não** tem docling
  nem pypdf.
- Os atalhos `.exe` da venv (`pip.exe`, `docling.exe`) e o `activate.bat`
  apontam para um caminho antigo: use sempre `.\venv\Scripts\python.exe -m
  pip ...` (ou recrie a venv).
- Agente num shell **Linux** que vê a pasta mas não o Windows (sem a venv, sem
  Docling, sem o Ollama do usuário, sem rede para instalar pacotes): rodam
  `post`, `profile` e todos os testes de `tests/` menos `excerpts`, com o
  `python3` local (precisa de pypdf, numpy e Pillow). A conversão real só roda
  no Windows: peça ao usuário e analise as saídas. Nesse shell, `rm` é
  bloqueado até o usuário permitir apagar; processos em segundo plano morrem no
  fim de cada comando (máx. ~3 min por comando: rode um caso de teste por vez,
  ex. `PDF2MD_FAKE_CASE=0`).
- **Ollama** em `http://localhost:11434`, paralelismo 1; modelo usado
  `gemma:gen` (`ollama list` mostra os outros). O fornecedor do modelo é
  escolhido por uso em `services.llm` (`ollama` ou `claude_cli`; README,
  "Services"); o `claude` do usuário fica em `~/.local/bin`, fora do PATH do
  Git Bash, e cada chamada conta no limite de uso da conta. Conversões **uma de cada vez**,
  senão as requisições entram em fila. As respostas do modelo variam entre
  execuções: para comparar saídas, use `--images ocr`.
- Conversão real de um trecho de 5–10 páginas leva de 1 a 5 minutos (Docling na
  CPU + modelo de visão).
- Git Bash (no Windows): ao gerar código Python por heredoc, `\\n` e `\w` podem
  ser alterados. Prefira editar os arquivos com a ferramenta de edição.
- Saídas de teste: `tests/runs/` (fora do git) ou a pasta temporária do agente;
  nunca a raiz do projeto.
- O relatório, por padrão, só traz os `[REVIEW]`. Para medir uma regra (contar
  alterações de um passo), rode com `--report all` (`tests.excerpts` já usa).

## Por onde continuar

1. Ler o `README.md`.
2. Rodar os testes rápidos (`python -m unittest tests.test_config
   tests.test_pipeline tests.test_document tests.test_figure_text tests.test_missing_text
   tests.test_out_of_order tests.test_rules tests.test_cli_llm tests.test_glossary
   tests.test_translate tests.test_pdf_images tests.test_image_triage
   tests.test_image_files`) e a regressão do `post`
   (`tests.test_regression_post`) antes de mudar qualquer coisa.
3. Pegar o próximo item do Roadmap do `README.md` que o usuário escolher.
