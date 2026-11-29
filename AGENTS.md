# Instruções para agentes

Ponto de entrada para um agente (Claude Code ou outro) que vai continuar este
projeto sem o histórico das conversas anteriores. Leia-o inteiro; depois leia
`PDF2MD.md` (como o pacote funciona) e `TODO.md` (o que falta).

## O que é este projeto

Conversão de livros de RPG em PDF para Markdown. O Markdown gerado é lido no
**Obsidian** (por isso callouts `> [!note]`, pasta de imagens `<nome>_files`,
marcador `` `📄 Pág. X` ``). Os livros são consultados como fonte de regras,
então a **fidelidade ao livro** importa mais que a aparência: nunca inventar
texto, valores ou títulos. O projeto se limita à conversão; o vault do Obsidian
onde os Markdowns são usados está fora do escopo.

| Caminho | Papel |
|---|---|
| `pdf2md/` | O pacote. Código e parâmetros em **inglês**; mensagens e documentação em português |
| `configs/default.json` | Ordem e parâmetros padrão dos passos |
| `PDF2MD.md` | Guia de manutenção: uso, arquitetura, configuração, regras e limites de cada passo (com os valores medidos), testes, limitações, histórico de decisões |
| `README.md` | Visão geral, início rápido, como colaborar e roadmap (em inglês) |
| `TODO.md` | Pendências (em inglês): ideias combinadas e problemas conhecidos, para implementar depois |
| `TRANSLATION_PLAN.md` | Plano original (em inglês) do glossário e da tradução; o que foi feito está em `PDF2MD.md` §5.26–5.27 |
| `glossary/` | `pares.json` (pares de livros EN/PT) e `glossario.tsv` (glossário único); fora do git |
| `.cache_traducao/` | cache da tradução por segmento; fora do git |
| `tests/` | Testes (`PDF2MD.md` §7); `tests/reference/` e `tests/golden/` são texto de livros, fora do git |
| `exemplos_pdfs/` | PDFs de teste (fora do git: direitos autorais); tabela em `PDF2MD.md` §6 |
| `pdf2md.bat` | `venv\Scripts\python.exe -m pdf2md` de qualquer pasta |
| `ferramentas/` | `pdfgrep.py` (busca no texto do PDF), `rodar_livros.sh [pasta]` (converte SWADE, Livro de Regras, Compêndio, Hell e The Abominable, um de cada vez), `avaliar_traducao.py` (tradução × edição oficial) |
| `prompts/markdown/` | Prompts do usuário para revisão **manual/assistida** de um Markdown já convertido; não são usados pelo pacote |
| `saida_livros/` | Conversões completas, fora do git |

## Estado atual (2026-11-29)

- O protótipo (`converter.py` original e `converter_v2.py`, um arquivo só com
  estado global) foi substituído pelo pacote `pdf2md/` e removido. O pacote é
  idêntico ao protótipo: `post` byte a byte nos 4 livros de referência;
  conversão inteira com Docling **falso** em 3 livros e com o Docling **real**
  em 5 trechos de 4 editoras (Markdown, relatório e imagens, modo `--images
  ocr`); `profile` e offset. As saídas do protótipo ficaram como referência em
  `tests/golden/`. O código dele está no git (`git log -- converter_v2.py`).
- Revisão da rodada real em modo `auto` (2026-11-28) achou problemas herdados
  do protótipo; as correções (texto sob figura, legendas duplicadas, colunas
  grudadas, títulos sobre imagem, números de página) estão em `PDF2MD.md` §9.
- Conversões finais de 2026-11-29 (SWADE, Livro de Regras, Compêndio, Hell,
  The Abominable) em `saida_livros/2026-11-29/`, corrigidas à mão depois
  (`PDF2MD.md` §9): uma reconversão desfaz as correções.
- Pontos de retomada do Docling dos 12 trechos de teste em `tests/runs/ckpt/`
  (fora do git): rodam os passos de novo sem converter (`PDF2MD.md` §7).
- **Tradução EN→PT** (2026-11-29): comandos `glossary` (glossário único em
  `glossary/glossario.tsv`, a partir de SWADE, Deadlands Rule book e Companion
  em inglês, convertidos em `saida_livros/en/`; em 2026-12-01 entraram os pares
  Marshal's Handbook ↔ Guia do Xerife e Player's Guide ↔ Guia do Pistoleiro,
  gerados só com esses dois e mesclados com os `proposed` antigos; backup
  anterior em `glossario.2026-12-01.antes.*`; `pares.json` voltou a ter os 5;
  todas as linhas pendentes revisadas, critérios em `PDF2MD.md` §5.26) e
  `translate` (modelo
  `gemma:gen`, escolhido pela avaliação). Tradução completa do Hell on the High
  Plains em `saida_livros/traducao/`. Ver `PDF2MD.md` §5.26–5.27.
- Próximos itens: tabela do topo de `TODO.md` (dois itens aguardam só a
  decisão do usuário de ligar). Item concluído sai de `TODO.md`, vira seção em `PDF2MD.md` §5 (e linha em §4.4 se for passo
  novo) e atualiza o Roadmap do `README.md`. `README.md`, `TODO.md` e
  `TRANSLATION_PLAN.md` são escritos em inglês. Commit só quando o usuário pedir.

## Como o usuário prefere trabalhar

- Responder em **português brasileiro**.
- **Conservador**: na dúvida, não alterar o conteúdo; marcar `[REVISAR]` no
  relatório. Errar "para menos" (não detectar) é aceitável; errar "para mais"
  (alterar texto certo) não é. Ver `PDF2MD.md` §5.6 e §9.
- Toda regra nova deve ser **medida em casos reais** antes de virar limite
  (ex.: abrir a imagem, comparar valores de casos bons × ruins), virar
  **parâmetro do passo** (nunca constante solta) e passar pelos testes. Se ela
  mudar uma saída de referência de propósito, regravar com
  `python -m tests.update_golden` e registrar o motivo em `PDF2MD.md` §9.
- Antes de implementar algo grande ou arriscado, apresentar a análise e
  esperar o "implemente". Ideias para depois vão para `TODO.md`.
- O usuário pode anexar PDFs novos para teste: rodar `profile` antes de
  converter.

## Ambiente e armadilhas conhecidas

- Windows 11, projeto em `C:\dev\pdf2md`. Python da venv:
  `C:\dev\pdf2md\venv\Scripts\python.exe` (Python 3.12, docling 2.150.1,
  pypdf, rapidocr + onnxruntime). O Python do sistema **não** tem docling nem
  pypdf.
- A venv foi criada quando o projeto ficava em `C:\dev\py312env`: o
  `python.exe` dela funciona, mas os atalhos `.exe` (`pip.exe`, `docling.exe`)
  e o `activate.bat` apontam para o caminho antigo. Use sempre
  `.\venv\Scripts\python.exe -m pip ...` (ou recrie a venv).
- Agente num shell **Linux** que vê a pasta mas não o Windows (sem a venv, sem
  Docling, sem o Ollama do usuário, sem rede para instalar pacotes): rodam
  `post`, `profile` e todos os testes de `tests/` menos `excerpts`, com o `python3` local (precisa de pypdf, numpy e Pillow).
  A conversão real só roda no Windows: peça ao usuário e analise as saídas.
  Nesse shell, `rm` é bloqueado até o usuário permitir apagar; processos em
  segundo plano morrem no fim de cada comando (máx. ~3 min por comando: rode
  um caso de teste por vez, ex. `PDF2MD_FAKE_CASE=0`).
- **Ollama** em `http://localhost:11434`, paralelismo 1. Modelos (2026-11-28):
  `gemma:gen` (o usado), `gemma:256`, `gemma4:12b`, `qwen:gen`, `qwen3.5:9b`,
  `bonsai:dev`, `bonsai-2:27b`. Conversões **uma de cada vez**, senão as
  requisições entram em fila. As respostas do modelo variam entre execuções:
  para comparar saídas, use `--images ocr`.
- Conversão real de um trecho de 5–10 páginas leva de 1 a 5 minutos (Docling na
  CPU + modelo de visão).
- Git Bash (no Windows): ao gerar código Python por heredoc, `\\n` e `\w` podem
  ser alterados. Prefira editar os arquivos com a ferramenta de edição.
- Saídas de teste: `tests/runs/` (fora do git) ou a pasta temporária do agente;
  nunca a raiz do projeto.
- O relatório, por padrão, só traz os `[REVISAR]`. Para medir uma regra (contar
  alterações de um passo), rode com `--report all` (`tests.excerpts` já usa).

## Por onde continuar

1. Ler `PDF2MD.md` e `TODO.md`.
2. Rodar os testes rápidos (`python -m unittest tests.test_config
   tests.test_pipeline tests.test_document tests.test_figure_text tests.test_missing_text
   tests.test_out_of_order tests.test_rules tests.test_cli_ollama tests.test_glossary
   tests.test_translate`) e a regressão do `post`
   (`tests.test_regression_post`) antes de mudar qualquer coisa.
3. Pegar o próximo item de `TODO.md` que o usuário escolher.
