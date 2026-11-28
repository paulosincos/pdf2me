# pdf2md

Converte livros de RPG em PDF para Markdown (lido no Obsidian), com Docling,
pypdf, OCR (rapidocr) e um modelo de visão local (Ollama).

## Instalação

```shell
py install 3.12
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install docling pypdf rapidocr onnxruntime
```

Ollama rodando localmente com um modelo de visão (padrão: `gemma:gen`).

## Uso

```shell
pdf2md.bat profile "livro.pdf"                           # levantamento rápido do PDF
pdf2md.bat convert "livro.pdf" -o saida --offset auto    # conversão
pdf2md.bat convert "livro.pdf" -o saida --offset 2 --pages 20-45 --images ocr
pdf2md.bat steps                                         # passos e parâmetros
```

`pdf2md.bat` = `venv\Scripts\python.exe -m pdf2md`. Tudo é configurável por JSON
(`configs/default.json`, `--config`, `--set passo.param=valor`).

## Documentação

- [PDF2MD.md](PDF2MD.md): guia de manutenção (uso, arquitetura, configuração, regras de cada passo, testes).
- [PENDENCIAS.md](PENDENCIAS.md): o que falta fazer.
- [AGENTS.md](AGENTS.md): instruções para agentes que forem continuar o trabalho.
- [PLANO_TRADUCAO.md](PLANO_TRADUCAO.md): plano (não iniciado) de tradução com dicionário oficial.
