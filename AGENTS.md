# Instruções para agentes

Este arquivo é o ponto de entrada para um agente (Claude Code ou outro) que
vai dar continuidade ao trabalho neste projeto sem o histórico da conversa
anterior. Leia-o inteiro antes de agir; depois leia `CONVERTER_V2.md` (como o
script funciona) e `PENDENCIAS.md` (o que falta fazer).

## O que é este projeto

Conversão de livros de RPG em PDF para Markdown. O Markdown gerado é lido no
**Obsidian** (por isso callouts `> [!note]`, pasta de imagens `<nome>_files`,
marcador `` `📄 Pág. X` ``). Os livros são consultados como fonte de regras,
então a **fidelidade ao livro** importa mais que a aparência: nunca inventar
texto, valores ou títulos.

O projeto se limita à conversão: o vault do Obsidian onde os Markdowns são
usados está fora do escopo.

Arquivos:

| Arquivo | Papel |
|---|---|
| `converter.py` | Script original (Docling + Ollama). Mantido como referência; não é mais evoluído |
| `converter_v2.py` | Script atual. Toda a evolução acontece aqui |
| `CONVERTER_V2.md` | Guia de manutenção: fluxo, regras, limites (com os valores medidos), livros de teste, como testar, limitações |
| `PENDENCIAS.md` | Ideias combinadas e problemas conhecidos, para implementar depois |
| `PLANO_TRADUCAO.md` | Plano (não iniciado) dos scripts de dicionário oficial e tradução de Markdown com o modelo local |
| `testes/regressao.py` | Regressão rápida (segundos): `--so-pos` nos Markdowns de `testes/referencia/` e compara contagens |
| `testes/trechos.py` | Conversão real dos trechos de teste (minutos), com o resultado esperado de cada um |
| `testes/referencia/` | Saídas da conversão original de 4 livros (entrada da regressão). Texto integral de livros: não publicar |
| `pdf2md.bat` | Atalho que chama o `converter_v2.py` |
| `prompts/markdown/` | Prompts do usuário para revisão **manual/assistida** de um Markdown já convertido (hierarquia de títulos, capitalização, links de página, revisão). Complementam o script; não são usados por ele |
| `*.md` / `*_imagens/` na raiz | Saídas antigas do `converter.py`; servem de comparação antes × depois |

Os PDFs de teste ficam em `exemplos_pdfs/` (fora do git: direitos autorais).
Ver a tabela de livros de teste em `CONVERTER_V2.md` §5.

## Estado atual (última sessão: 2026-11-28)

- `converter_v2.py` testado em trechos de 6 livros de 3 editoras
  (Deadlands/Savage Worlds, Tormenta 20, Numenera) e com conversões completas
  de Compêndio, Livro de Regras e Savage Worlds em `saida_livros/`. Recursos e
  regras: `CONVERTER_V2.md` §4.
- `ferramentas/`: `pdfgrep.py` (busca no texto do PDF; cache
  `saida_livros/_texto_*.txt`) e `rodar_livros.sh` (reconverte os 3 livros em
  sequência). `conferir_notas.py` e `ver.py` foram usados para conferir notas
  do vault contra os livros; dependem do vault e estão fora do escopo atual.
- **Fora do git** (`.gitignore`): `exemplos_pdfs/`, `saida_livros/` e `testes/referencia/` (texto
  integral de livros, direitos autorais: nunca publicar), `testes/saida/`
  (regenerada pela regressão) e `__pycache__/`. Commit só quando o usuário pedir.
- Regressão rápida passando com: Savage Worlds 964/85, Livro de Regras 586/70,
  Compêndio 267/18, Hell on the High Plains 552/54 (alterações/`[REVISAR]`).
- OCR das figuras usa rapidocr + onnxruntime (instalados no venv).
- Próximo item sugerido: o nº 1 de `PENDENCIAS.md`.

## Como o usuário prefere trabalhar

- Responder em **português brasileiro**.
- **Conservador**: na dúvida, não alterar o conteúdo; marcar `[REVISAR]` no
  relatório. Errar "para menos" (não detectar) é aceitável; errar "para mais"
  (alterar texto certo) não é. Ver o raciocínio em `CONVERTER_V2.md` §4.6 e §8.
- Toda regra nova deve ser **medida em casos reais** antes de virar limite
  (ex.: abrir a imagem, comparar valores de imagens boas × ruins) e **testada
  contra a regressão** (`CONVERTER_V2.md` §6).
- Antes de implementar algo grande ou arriscado, apresentar a análise e
  esperar o "implemente". Ideias para depois vão para `PENDENCIAS.md`.
- O usuário pode anexar PDFs novos para teste; levantar o perfil do PDF
  (marcadores, offset, fontes) antes de converter.

## Ambiente e armadilhas conhecidas

- Windows 11. Python da venv: `C:\dev\pdf2md\venv\Scripts\python.exe`
  (Python 3.12, docling 2.150.1, pypdf). O Python do sistema **não** tem
  docling nem pypdf.
- A venv foi criada quando o projeto ficava em `C:\dev\py312env`. O
  `python.exe` dela funciona, mas os atalhos `.exe` (`pip.exe`, `docling.exe`) e
  o `activate.bat` ainda apontam para o caminho antigo: use sempre
  `.\venv\Scripts\python.exe -m pip ...` (ou recrie a venv).
- Agente num shell Linux (sem acesso ao Python do Windows): a regressão
  `--so-pos` roda com o `python3` local, que só precisa de pypdf, numpy e Pillow:
  `python3 -c "import sys; sys.path.insert(0,'testes'); import regressao as r; r.PYTHON=sys.executable; r.main()"`.
  A conversão real (Docling + Ollama em `localhost`) só roda no Windows.
- **Ollama** em `http://localhost:11434`, paralelismo 1. Modelos instalados
  (2026-11-28): `gemma:gen` (o usado), `gemma:256`, `gemma4:12b`, `qwen:gen`,
  `qwen3.5:9b`, `bonsai:dev`, `bonsai-2:27b`. Rodar conversões **uma de cada
  vez** (em sequência), senão as requisições entram em fila.
- Conversão real de um trecho de 5–10 páginas leva de 1 a 5 minutos (Docling
  na CPU + modelo de visão). Rodar em segundo plano e com timeout longo.
- Bash do agente é Git Bash: ao gerar código Python por heredoc, `\\n` e `\w`
  podem ser alterados e um `assert` de substituição falha (aconteceu mais de
  uma vez). Prefira editar `converter_v2.py` com a ferramenta de edição de
  arquivos, não por scripts de substituição.
- `rm -rf "$VAR"/*` é bloqueado pela proteção do agente; use pastas de saída
  novas para cada teste em vez de apagar.
- `py_compile` cria `__pycache__` na raiz do projeto; apague depois
  (`rm -rf __pycache__`).
- Saídas de teste: use a pasta temporária do agente, nunca a raiz deste projeto.

## Por onde continuar

1. Ler `CONVERTER_V2.md` e `PENDENCIAS.md`.
2. Rodar `.\venv\Scripts\python.exe testes\regressao.py` para confirmar que
   tudo compila e que as contagens batem antes de mudar qualquer coisa.
3. Pegar o próximo item de `PENDENCIAS.md` que o usuário escolher (ordem
   sugerida na tabela do topo daquele arquivo). Item concluído sai de
   `PENDENCIAS.md` e vira seção em `CONVERTER_V2.md` §4.
