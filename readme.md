# Instruções

Instalar Python Manager

Instalar python 3.12 e criar environment

```shell
py install 3.12
py -3.12 -m venv venv
```

Instalar docling e pypdf

```shell
.\venv\Scripts\python.exe -m pip install docling pypdf
```

Ter o Ollama rodando localmente com um modelo de visão (padrão do `converter_v2.py`: `gemma:gen`).

Pronto pra rodar.

## Scripts

- `converter.py` (via `pdf2md.bat`): versão original.
- `converter_v2.py`: versão atual, com correção de títulos, tabelas, imagens e quadros. Uso, regras e testes em [CONVERTER_V2.md](CONVERTER_V2.md).

```shell
.\venv\Scripts\python.exe converter_v2.py "livro.pdf" [pasta_saida] OFFSET [--paginas=A-B]
```

## Documentação

- [CONVERTER_V2.md](CONVERTER_V2.md): guia de manutenção do `converter_v2.py`.
- [PENDENCIAS.md](PENDENCIAS.md): ideias e problemas conhecidos para depois.
- [AGENTS.md](AGENTS.md): ponto de entrada para agentes de IA que forem continuar o trabalho.
