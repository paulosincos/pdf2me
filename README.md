# pdf2md

Converts tabletop RPG books from PDF to Markdown, meant to be read in
**Obsidian** (`> [!note]` callouts, images in `<name>_files/`, a
`` `📄 Pág. X` `` marker with the printed page number). It uses
[Docling](https://github.com/docling-project/docling) for the layout, pypdf to
check text, bookmarks and fonts, OCR (rapidocr) and a local vision model
(Ollama) for figures.

The books are used as rules references, so **fidelity to the book comes before
looks**: the converter never invents text, values or headings. When it is not
sure, it leaves the text alone and logs a `[REVISAR]` ("review") entry in the
report, to be checked against the PDF.

The books processed so far are in Portuguese, and so are the tool's messages,
reports and the maintenance guide (`PDF2MD.md`). Code, step names and
parameters are in English.

## Quick start

Requirements: Windows, Python 3.12 and, for a full conversion,
[Ollama](https://ollama.com) running at `http://localhost:11434` with a vision
model (default `gemma:gen`; change it with `--model`).

```shell
git clone <repository-url> pdf2md
cd pdf2md
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -e ".[docling,ocr]"

# 1. survey the PDF (seconds): bookmarks, page offset, fonts, images
pdf2md.bat profile "book.pdf"

# 2. convert an excerpt with OCR only (no Ollama needed)
pdf2md.bat convert "book.pdf" -o out --pages 20-30 --offset auto --images ocr

# 3. full conversion
pdf2md.bat convert "book.pdf" -o out --offset auto
```

`pdf2md.bat` is `venv\Scripts\python.exe -m pdf2md` and works from any folder.
After `pip install -e .` there is also a `pdf2md` command.

To check the installation without any PDF (seconds):

```shell
.\venv\Scripts\python.exe -m unittest tests.test_config tests.test_pipeline tests.test_document tests.test_figure_text tests.test_missing_text tests.test_out_of_order tests.test_rules tests.test_cli_ollama tests.test_glossary tests.test_translate
```

## Usage

| Command | Purpose |
|---|---|
| `convert BOOK.pdf [-o DIR]` | conversion (Docling + steps); `--pages A-B` converts an excerpt |
| `post BOOK.md --pdf BOOK.pdf` | only the post-processing of an already converted Markdown (no Docling, no Ollama) |
| `profile BOOK.pdf` | quick survey of the PDF, pypdf only; run it before converting a new book |
| `steps` | lists steps, parameters, engines and services |
| `config [--config FILE]` | prints the final config |

Most used options:

| Option | Effect |
|---|---|
| `--offset N\|auto` | (PDF page) − (printed page); `auto` estimates it from the printed numbers |
| `--images auto\|ocr\|model` | how figures are read; `ocr` does not use the model and gives reproducible output |
| `--model NAME` | Ollama model |
| `--set step.param=VALUE` | changes a step parameter (VALUE as JSON) |
| `--enable S` / `--disable S` | turns a step on/off |
| `--config FILE` | custom JSON config (can inherit from another with `"extends"`) |
| `--report review\|all` | report with only the `[REVISAR]` entries (default) or with every change |
| `--engine-set checkpoint_out=true` | saves Docling's result so the steps can run again without reconverting |

Full list: `PDF2MD.md` §2 and §4.

Outputs, next to the PDF or in `-o DIR`:

- `<name>.md`: the Markdown.
- `<name>_files/`: the illustrations.
- `<name>.relatorio.txt`: what is worth checking in the PDF (`[REVISAR]`).
- `<name>.relatorio.jsonl`: the same entries, one per line, with the step that
  wrote each one.

Converting 5–10 pages takes 1 to 5 minutes (Docling on the CPU plus the vision
model). Ollama serves one request at a time: run **one conversion at a time**.

## How it works

A conversion is a sequence of small **steps**, each in its own module, enabled,
disabled and parameterised through JSON (`configs/default.json`):

```text
pre (reads the PDF with pypdf) → engine: PDF → Docling document → process (figures, boxes)
    → engine: document → Markdown → post (headings, tables, joins, warnings) → output (callouts, boxes)
```

- **Headings**: from the PDF bookmarks; without bookmarks, from font size.
- **Figures**: real PDF text covered by a figure is recovered from the PDF;
  drawings containing text are transcribed by OCR or by the model.
- **Boxes** (sidebars) become callouts; a box that splits a sentence is moved
  only when the model confirms it.
- **Joins** of paragraphs and list items split by a page or column break happen
  only when the PDF text confirms the continuation.
- **Warnings**: unrecognised or misaligned tables, missing text, out-of-order
  text.

The pipeline rejects a config with an unknown step or parameter, or an invalid
order, before running. Details of each step and the reason for every threshold:
`PDF2MD.md` §3–§5.

## Contributing

### Read first

1. This README.
2. [PDF2MD.md](PDF2MD.md) (Portuguese): the maintenance guide. Architecture
   (§3), configuration and step table (§4), rules and measured values of each
   step (§5), test books (§6), tests (§7), limitations (§8) and decision log
   (§9).
3. [TODO.md](TODO.md): what is open and the status of each item.
4. [AGENTS.md](AGENTS.md) (Portuguese): instructions for AI agents (Claude Code
   and others), environment and known pitfalls. Also useful for newcomers.

### Principles

- **Conservative**: failing to fix a case is acceptable; changing correct text
  is not. When in doubt, leave it and log `[REVISAR]`.
- **Measure before deciding**: every new rule is measured on real cases (open the
  image, compare good × bad cases) before it becomes a threshold.
- **No loose constants**: every threshold is a step parameter, with the measured
  value in the docstring and in `PDF2MD.md` §5.
- **Languages**: code, step names and parameters in English; messages, reports,
  `PDF2MD.md` and `AGENTS.md` in Portuguese; `README.md`, `TODO.md` and
  `TRANSLATION_PLAN.md` in English.

### Layout

| Path | Role |
|---|---|
| `pdf2md/` | the package: `cli.py`, `pipeline.py`, `config.py`, `step.py`, `report.py` |
| `pdf2md/steps/{pre,process,post,output}/` | one module per step |
| `pdf2md/glossary/`, `pdf2md/translate/`, `pdf2md/steps/translate/` | glossary extractor and translator (`configs/translate.json`) |
| `pdf2md/engines/` | engines: `docling` and `markdown` (reads a ready `.md`) |
| `pdf2md/pdf/`, `pdf2md/vision/` | PDF reading (pypdf); OCR, Ollama and figure reading |
| `configs/default.json` | default order and parameters of the steps |
| `tests/` | unit and regression tests |
| `ferramentas/` | `pdfgrep.py` (search the PDF text), `rodar_livros.sh` (converts the reference books), `avaliar_traducao.py` (translation vs. the official edition) |
| `prompts/markdown/` | prompts for manual review of a converted Markdown (not used by the package) |

**Outside git** (copyright): `exemplos_pdfs/` (test PDFs), `tests/reference/` and
`tests/golden/` (book text used by the regression tests), `tests/runs/` and
`saida_livros/` (conversions). A clean clone runs only the unit tests; the
regression tests are skipped without failing. Ask the maintainer for these files
if you are going to change text rules.

### Tests

| Command | Time | Needs |
|---|---|---|
| unit tests (line in Quick start) | seconds | nothing |
| `python -m unittest tests.test_regression_post` | ~3 min | files outside git |
| `python -m unittest tests.test_regression_fake_docling` | ~2 min | files outside git (fake Docling: no Docling, no Ollama) |
| `python -m unittest discover -s tests -t .` | ~6 min | everything |
| `python -m tests.excerpts [filter] [--images ocr]` | minutes per excerpt | Docling and Ollama; output is reviewed by hand |

The regression tests compare byte by byte with the golden outputs. If a change
alters a golden output **on purpose**: check the diff, rewrite with
`python -m tests.update_golden` and record the reason in `PDF2MD.md` §9.

### Workflow for a change

1. Pick an item from `TODO.md` (or propose a new one there).
2. Run the quick tests and `tests.test_regression_post` before changing anything.
3. For large or risky changes, describe the analysis and measurements and wait
   for approval before implementing.
4. New step: module in `pdf2md/steps/<phase>/`, imported in the phase's
   `__init__.py`, entry in `configs/default.json`, test, section in `PDF2MD.md`
   §5 and a row in the §4.4 table (step contract: `PDF2MD.md` §3.2).
5. To iterate quickly on a real conversion, use the checkpoint
   (`checkpoint_out` once, then `--engine-set checkpoint_in=FILE.docling.json`).
6. When done: remove the item from `TODO.md`, document it in `PDF2MD.md` and
   update the Roadmap below.

## Roadmap

Summary of [TODO.md](TODO.md) (2026-11-29).

**Awaiting decision** (implemented, off by default, measured with no errors):

- Join paragraphs by column position when the text check fails
  (`join_split_paragraphs.position_check`).
- Join list items whose continuation starts with an uppercase letter
  (`join_split_list_items.uppercase_continuation`).

**Next** (small or already measured):

- Replace Docling's `&amp;` with `&`.
- Rules suggested by the manual fixes of the final conversions: compound-word
  hyphen at a line break, content line equal to the running footer, warning for
  sentences split into short pieces, joins across an image or page marker, Wild
  Card icon read as "c".
- Rebuild table continuations that come out as loose lines (vehicles,
  equipment), checked against the PDF text.
- Re-insert PDF text missing from the Markdown when the place is unambiguous
  (the warning exists; still to be measured on the next conversions).

**Later** (hard or without a defined solution):

- Reorder text that flows around figures (the warning exists).
- Rebuild grid-less tables from PDF coordinates.
- Insert recovered images at their exact position.
- Detect boxes that do not start with their title.
- Let the local model decide ambiguous cases already marked `[REVISAR]`.

**Translation EN → PT (done, 2026-11-29):** `pdf2md glossary` builds a single
TSV glossary of official terms from books available in both languages (headings
matched by content, stat blocks by votes), and `pdf2md translate` translates a
converted Markdown with the local model, using the glossary, automatic checks
and a per-segment cache (`PDF2MD.md` §5.26–5.27). Open items in
[TODO.md](TODO.md) (translation section); the original plan is in
[TRANSLATION_PLAN.md](TRANSLATION_PLAN.md).

## License

[MIT](LICENSE). The books used in the tests are not part of the repository.
