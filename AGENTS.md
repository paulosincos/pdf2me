# Instruções para agentes

Este arquivo é o ponto de entrada para um agente (Claude Code ou outro) que
vai dar continuidade ao trabalho neste projeto sem o histórico da conversa
anterior. Leia-o inteiro antes de agir; depois leia `CONVERTER_V2.md` (como o
script funciona) e `PENDENCIAS.md` (o que falta fazer).

## O que é este projeto

Conversão de livros de RPG em PDF para Markdown, para uso num vault do
Obsidian (`C:\Users\paulo\OneDrive\MyKB\Deadlands`, cenário Deadlands / SWADE,
em pt-BR). As notas do vault são consultadas como fonte de regras, então a
**fidelidade ao livro** importa mais que a aparência: nunca inventar texto,
valores ou títulos.

Arquivos:

| Arquivo | Papel |
|---|---|
| `converter.py` | Script original (Docling + Ollama). Mantido como referência; não é mais evoluído. A alteração não commitada nele (nome do modelo `gemma-geral` → `gemma-general`) é do usuário. O modelo hoje se chama `gemma:gen` |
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

Os PDFs de teste ficam no vault (`C:\Users\paulo\OneDrive\MyKB\Deadlands\*.pdf`),
não neste projeto. Ver a tabela de livros de teste em `CONVERTER_V2.md` §5.

## Estado atual (última sessão: 2026-11-28)

- `converter_v2.py` implementado e testado em trechos de 6 livros de 3
  editoras (Deadlands/Savage Worlds, Tormenta 20, Numenera). Em 2026-11-28
  ganhou offset automático, modo perfil, remoção de marca d'água/cabeçalho
  corrido, deslocamento de quadros pelo modelo, novas tentativas no Ollama e
  `--config`; e foram feitas as primeiras conversões completas (Compêndio,
  Livro de Regras, Savage Worlds) em `saida_livros/`.
- `saida_livros/` também tem as ferramentas usadas para conferir as notas de
  `Regras/` do vault contra os livros: `conferir_notas.py` (alinha nota × seção
  do livro, lista sobra/falta/campos/página), `ver.py` (nota e seção lado a
  lado) e `pdfgrep.py` (busca no texto do PDF; cache `_texto_*.txt`). Os
  `_texto_*.txt` e os `.md` convertidos são texto integral dos livros: não
  publicar.
- `converter_v2.py`, `CONVERTER_V2.md`, `PENDENCIAS.md`, `AGENTS.md`,
  `CLAUDE.md`, `testes/` e `saida_livros/` **não estão commitados**. Commit só
  quando o usuário pedir; perguntar antes se `testes/referencia/` e
  `saida_livros/` (texto integral de livros) devem entrar no git ou no
  `.gitignore`.
- Regressão rápida passando com: Savage Worlds 905/77, Livro de Regras 490/60,
  Compêndio 230/13, Hell on the High Plains 464/52 (alterações/`[REVISAR]`).
- O `pdf2md.bat` já chama o `converter_v2.py`.
- Em 2026-11-28 também: títulos sobre imagem, recuperação do texto do PDF engolido
  por figuras, `--imagens=auto|ocr|modelo` (OCR com rapidocr + onnxruntime no venv)
  e plano de tradução em `PLANO_TRADUCAO.md`.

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

- Windows 11. Python da venv: `C:\dev\py312env\venv\Scripts\python.exe`
  (Python 3.12, docling 2.150.1, pypdf). O Python do sistema **não** tem
  docling nem pypdf.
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
  (`rm -rf /c/dev/py312env/__pycache__`).
- Saídas de teste: use a pasta temporária do agente, nunca o vault nem a raiz
  deste projeto.
- Nunca altere as notas do vault (os livros já corrigidos estão em
  `...\Deadlands\Livros\`) sem pedido explícito.

## Por onde continuar

1. Ler `CONVERTER_V2.md` e `PENDENCIAS.md`.
2. Rodar `.\venv\Scripts\python.exe testes\regressao.py` para confirmar que
   tudo compila e que as contagens batem antes de mudar qualquer coisa.
3. Pegar o próximo item de `PENDENCIAS.md` que o usuário escolher (ordem
   sugerida no topo daquele arquivo).
