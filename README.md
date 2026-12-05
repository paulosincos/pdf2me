# pdf2md

Converts tabletop RPG books from PDF to Markdown, meant to be read in
**Obsidian** (`> [!note]` callouts, images in `<name>_files/`, a
`` `📄 Pág. X` `` marker with the printed page number). It uses
[Docling](https://github.com/docling-project/docling) for the layout, pypdf to
check text, bookmarks and fonts, OCR (rapidocr) and a vision model for figures
(local Ollama by default, or the Claude Code CLI). It also builds an EN→PT
glossary of official terms and translates converted books with it.

The books are used as rules references, so **fidelity to the book comes before
looks**: the converter never invents text, values or headings. When it is not
sure, it leaves the text alone and logs a `[REVIEW]` entry in the
report, to be checked against the PDF.

Code, messages, reports and this README are in English. The books processed so
far are in Portuguese: the words the converter matches in book text
("CAPÍTULO", table headers, PT stopwords) stay in Portuguese, as does what goes
into the Markdown (the `📄 Pág. X` marker, image alt text). `AGENTS.md`
(instructions for AI agents) is in Portuguese.

## Contents

1. [Quick start](#quick-start)
2. [Installation](#installation)
3. [Usage](#usage)
4. [Architecture](#architecture)
5. [Configuration](#configuration)
6. [Step rules](#step-rules)
7. [Glossary and translation](#glossary-and-translation)
8. [Test books](#test-books)
9. [Tests](#tests)
10. [Known limitations](#known-limitations)
11. [Decisions](#decisions)
12. [Contributing](#contributing)
13. [Roadmap](#roadmap)

## Quick start

Requirements: Windows, Python 3.12 and, for a full conversion,
[Ollama](https://ollama.com) running at `http://localhost:11434` with a vision
model (default `gemma:gen`; change it with `--model`), or the
[Claude Code CLI](https://docs.claude.com/en/docs/claude-code) with
`--provider claude_cli` (see [Services](#services)).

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

`pdf2md.bat ARGS` runs `venv\Scripts\python.exe -m pdf2md ARGS` from any folder.
After `pip install -e .` there is also a `pdf2md` command.

To check the installation without any PDF (seconds):

```shell
.\venv\Scripts\python.exe -m unittest tests.test_config tests.test_pipeline tests.test_document tests.test_figure_text tests.test_missing_text tests.test_out_of_order tests.test_rules tests.test_cli_llm tests.test_glossary tests.test_translate tests.test_pdf_images tests.test_image_triage tests.test_image_files
```

## Installation

```shell
py install 3.12
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install docling pypdf rapidocr onnxruntime
```

- **Python ≥ 3.10** (the project venv is 3.12).
- **Docling**: PDF conversion (layout, text, tables, figures). Tested with
  docling 2.150.1 / docling-core 2.107.0. Only the `docling` engine needs it;
  `post`, `profile` and the quick tests run with pypdf and Pillow only.
- **pypdf**: bookmarks, text with font and position, soft masks of images.
- **pypdfium2** (BSD-3/Apache-2.0; installed with Docling's dependencies, but
  declared here): list, position and pixels of the embedded images, renders of
  page areas.
- **jpeglib** (optional, extra `jpeg`; MPL-2.0): with `--image-format preserve`,
  mirrored/turned JPEGs are turned without new loss; without it they are saved
  as WebP lossless.
- **rapidocr + onnxruntime** (optional): OCR of figures. Without them only the
  OCR is off.
- **Ollama** at `http://localhost:11434` with a vision model (default
  `gemma:gen`), parallelism 1: images go one at a time (costs time, not errors).
  A conversion checks at the start that the model exists (except with
  `--images ocr`, which does not use it).
- Optional: the **Claude Code CLI** (`claude`, logged in), for the
  `claude_cli` provider. Found on the PATH or in `~/.local/bin` (where the
  native installer puts it); otherwise set `services.claude_cli.command`.
- Optional: `coverage` (test coverage).
- Always use `.\venv\Scripts\python.exe -m pip ...`: the venv's `.exe`
  shortcuts (`pip.exe`...) point to an old project path.

## Usage

```shell
# full conversion (output next to the PDF, or in -o DIR)
pdf2md.bat convert "book.pdf" -o out --offset 2

# excerpt (PDF pages), offset found automatically, OCR only (no model)
pdf2md.bat convert "book.pdf" -o out --pages 30-45 --offset auto --images ocr

# only the post-processing of an already converted Markdown (no Docling, no Ollama)
pdf2md.bat post "book.md" --pdf "book.pdf" --offset 2

# PDF survey (seconds, pypdf only): bookmarks, offset, fonts, images, repeated lines
pdf2md.bat profile "book.pdf" [--save [DIR]]

# images: review folder before converting (seconds, no Docling) ...
pdf2md.bat images review "book.pdf" -o out --offset 2 [--only-doubt] [--all]
# ... and redo the image files of a conversion without touching the text
pdf2md.bat images extract "book.pdf" "out\book.md" [--only p047-01 ...] [--image-format preserve] [--dry-run]

# steps, parameters, engines and services; final config
pdf2md.bat steps
pdf2md.bat config --config configs\example.json

# EN->PT glossary from pairs of already converted books
pdf2md.bat glossary glossary\pairs.json [-o glossary\glossary.tsv]

# EN->PT translation of an already converted Markdown
pdf2md.bat translate "book.md" [--pages 10-20] [--side-by-side]
```

| Option | Effect |
|---|---|
| `--offset N\|auto` | (PDF page) − (printed page). Book page 1 = PDF page 3 → 2. `auto` estimates it from the printed numbers. Default: `"offset"` of the config, else 0 |
| `--pages A-B` | only PDF pages A to B; output `<name>.pA-B.md`, images in `<name>.pA-B_files/` |
| `--config FILE\|NAME` | JSON config; default `configs/default.json` |
| `--set step.param=VALUE` | a step parameter (VALUE read as JSON) |
| `--enable S` / `--disable S` | turns a step on/off |
| `--engine-set PARAM=VALUE` | an engine parameter |
| `--service section.key=VALUE` | a service, e.g. `ollama.model=qwen:gen`, `llm.translate=claude_cli` |
| `--images auto\|ocr\|model` | shortcut for `--service images.mode=...`; `ocr` never uses the model and gives reproducible output |
| `--provider ollama\|claude_cli` | shortcut for `--service llm.provider=...`: model provider of every use without its own |
| `--model NAME` | model of the `--provider` provider (else of `services.llm.provider`), e.g. `--provider claude_cli --model opus` |
| `--report review\|all` | report with only the `[REVIEW]` entries (default) or with every change |
| `--image-review auto\|manual\|doubt` | `auto` (default): accept the image pre-triage; `manual`/`doubt`: write the review folder (all images / only the doubtful ones) and stop; the same command run again applies it. See [Images](#images-collect_images-handle_figures-export) |
| `--image-format webp\|preserve` | `webp` (default): WebP q92, lossless transparency; `preserve`: no new loss (original JPEG bytes, else WebP lossless) |
| `--webp-quality N` | quality of `webp` (default 92) |

Outputs, next to the PDF or in `-o DIR`:

- `<name>.md`: the Markdown, with `` `📄 Pág. X` `` (printed page) before each page.
- `<name>_files/`: illustrations, named by printed page (`p047-01.webp`,
  `p047-01_labels.webp`, `p047-crop-01.webp`, `p047-page.webp`; see
  [Images](#images-collect_images-handle_figures-export)).
- `<name>.image-manifest.json`: every image file and how to make it again
  (used by `pdf2md images extract`).
- `<name>.image-decisions.json`: the user's image decisions (review folder,
  format of one image); reused by every reconversion. Never deleted by the tool.
- `<name>_review/`: only after `pdf2md images review` or `--image-review
  manual|doubt`.
- `<name>.report.txt`: by default only the `[REVIEW]` entries (uncertain
  decisions worth checking in the PDF), with a first `#` line saying how many
  automatic changes were omitted. With `--report all`, every change.
- `<name>.report.jsonl`: the same entries, one JSON line each, with the step
  that wrote it (`step`).
- `<name>.docling.json`: only with `--engine-set checkpoint_out=true`.

Run `profile` before converting a new book (it shows the estimated offset and
the divergent pages), or use `--offset auto`. Converting 5–10 pages takes 1 to
5 minutes (Docling on the CPU plus the vision model). Ollama serves one request
at a time: run **one conversion at a time**. With `claude_cli`, each call starts
a `claude` process (a few seconds) and counts against the account's usage
limits: fine for the translation and `move_boxes`, heavy for every figure of a
whole book.

## Architecture

```text
pdf2md/
  cli.py          commands convert | post | profile | glossary | translate | steps | config
  pipeline.py     builds the steps from the config, validates, runs
  config.py       JSON with "extends" and command-line overrides
  services.py     defaults and validation of the "services" section (llm, ollama, claude_cli, images, glossary)
  context.py      Context: PDF (pypdf), offset, report, ctx.data, intermediate, services
  document.py     Document: "text" and "pages" views
  report.py       report (.report.txt and .report.jsonl)
  step.py         Step class + registry (@register)
  text.py         normalize, compact, similar, box mark ⟦Qn⟧
  headings.py     is_label, is_fake_heading, TABLE_KEYS
  profile.py      profile command
  pdf/            pypdf reading: bookmarks, fonts, text, drawing, offset
  llm/            model providers: base (interface, retries), ollama, claude_cli; provider per use
  vision/         ocr (rapidocr), reader (auto|ocr|model), images (pixel measures)
  engines/        base (contract), markdown (reads a ready .md), docling + docling_export
  steps/pre|process|post|output/   one module per step
  steps/translate/                 translation steps
  glossary/       glossary command: table (TSV), sources, content, align, stats, extract
  translate/      blocks, protect, lookup, direct, model, checks, cache
configs/default.json               default order and parameters of the steps
configs/translate.json             translation steps (markdown engine)
tools/                             pdfgrep.py (search the PDF text), run_books.sh (converts the
                                   reference books one at a time), evaluate_translation.py (translation
                                   vs. the official edition)
prompts/review-conversion/         prompts for manual review of a converted Markdown (not used by the package)
prompts/review-translation/        prompt for manual review of a translation (not used by the package)
tests/                             unit and regression tests
```

### Phases

```text
pre (PDF analysis) → engine.load (PDF → intermediate) → process (on the intermediate)
    → engine.export (intermediate → Markdown) → post (on the Markdown) → output (final touches)
```

Inside each phase, steps run in the order of the config's `steps` list
(`pdf2md steps` shows it). The pipeline **rejects** a config with an unknown
step, parameter or type, a step out of phase order, an unmet dependency or an
order that violates `after`, instead of running it wrong.

### Step contract (`step.py`)

Each step is a class registered with `@register`, in its own module under
`steps/<phase>/`, that declares:

| Attribute | Purpose |
|---|---|
| `name` | name used in the config and the report |
| `phase` | `pre`, `process`, `post` or `output` |
| `view` | `text` or `pages`: the `Document` view the step uses (documentation only; conversion is automatic) |
| `params` | parameters with default values; the config overrides them; a wrong type or unknown name is an error |
| `requires` / `uses` | `ctx.data` keys required / read if present (`None` otherwise) |
| `provides` | keys the step writes into `ctx.data` |
| `after` | steps that, when enabled, must run first |
| `engines` | engines the step works with (mandatory in `process`); with another engine the step is skipped |

`run(ctx, doc)` gets the parameters in `self.p` and returns the `Document`
(post/output) or `None` (pre/process). It writes to the report with
`ctx.report.add(msg)` / `ctx.report.review(msg)`. The module docstring says what
goes in, what comes out and the measured values behind each threshold.

**New step:** a module in `steps/<phase>/`, imported in the phase's
`__init__.py`; an entry in `configs/default.json`; a test; a row in the step
table and its rules in [Step rules](#step-rules).

### Document and pages

`Document` has two interchangeable views: `doc.text` (the whole Markdown) and
`doc.pages` (list of `Page(pdf_page, lines)`, split at the page markers). The
conversion happens only when a step asks for the other view, and joining puts
the markers (`PAGE_MARKER`) back with the printed page. A step may change
`page.lines` in place.

### Engines

Contract of the exported Markdown (`engines/base.py`): a page marker before each
page's content; `#` headings (any level; `post` steps fix them); Markdown
tables; images `![...](<name>_files/...)`; box text with the mark `⟦Qn⟧` at the
end of each item (output steps build the callout).

- **`docling`** (`engines/docling.py`): `load` converts the PDF (TableFormer
  `accurate`, figure and page images at scale 2) and creates the `DoclingState`
  in `ctx.intermediate`. `export` (`engines/docling_export.py`) places the
  embedded images Docling did not detect (`recover_missing_images`; a temporary
  token in the text of the anchor item marks the place), exports the **whole**
  document at once, puts each transcription in place of its image, maps blocks
  to pages, rescues almost empty pages through the image reader
  (`rescue_empty_pages`) and writes the image manifest. When the page breaks do
  not match the pages (`per_page_on_mismatch`), each page is exported
  separately.
- **Checkpoint**: `--engine-set checkpoint_out=true` saves the
  `DoclingDocument` right after conversion (`<name>.docling.json`);
  `--engine-set checkpoint_in=FILE.docling.json` reads it instead of
  converting, and the following steps run in seconds (needs only docling-core).
- **`markdown`** (`engines/markdown.py`): reads a ready Markdown (`post`
  command); without an intermediate, `process` steps and the steps declared
  only for `docling` (`move_boxes`) are skipped.
- **Another engine** (Marker, PyMuPDF...): a class with `load`/`export` in
  `engines/`, registered with `@register_engine`, following the contract above.
  `process` steps are engine-specific.

### Services

`ctx.llm(use)` (model client, `llm/`), `ctx.ocr` (rapidocr loaded on first
use, cached per image) and `ctx.image_reader` (OCR × model) are created on
demand from the config's `services` section and shared by the engine and the
steps.

**Model providers (`llm/`).** Every provider implements one interface
(`llm/base.py`): `chat(text, images=..., system=..., max_tokens=...,
temperature=..., seed=..., reasoning_effort=...)`, `describe_image`, `ask`,
`check` (stops the run early when the provider cannot be used) and
`cache_name` (translation cache key). Optional arguments a provider does not
support are ignored, with one warning per run. Retries are common to all.

| Provider | How it calls the model | Supports |
|---|---|---|
| `ollama` | `POST {url}/v1/chat/completions` (OpenAI-compatible API); `check` lists `/api/tags` | everything |
| `claude_cli` | `claude -p --output-format json` per call, prompt on stdin (details below) | text and images; no `temperature`, `seed`, `max_tokens` or `reasoning_effort` |

The provider is chosen **per use** (`services.llm`): `images` (figure
transcription, `vision/reader.py`), `text` (short questions, `move_boxes`) and
`translate` (`translate_model`). An empty use takes `services.llm.provider`.
There is one client per provider, shared by the uses. Example: figures with
Ollama and the translation with Claude:

```shell
.\pdf2md.bat translate BOOK.md --service llm.translate=claude_cli --service claude_cli.model=opus
```

**`claude_cli` calls.** Each call runs in a new empty temporary folder
(`pdf2md-claude-*`), deleted at the end of the call, also on error or timeout
(a warning is printed if it cannot be deleted):

- the folder is the working directory, so the project's `CLAUDE.md`/`AGENTS.md`
  are not loaded into the prompt; `--setting-sources ""` skips the user and
  project settings (hooks, permissions), `--strict-mcp-config` the MCP servers,
  `--no-session-persistence` the session files;
- without images no tool is enabled (`--tools ""`); with images they are saved
  there as `image_N.png` and only the `Read` tool is enabled, the prompt starting
  with "Read the image file image_1.png ...";
- `--system-prompt` is the step's system prompt, or a short "answer only with
  what is asked" one (never Claude Code's default coding prompt);
- `--bare` is not used: it would only accept an API key, not the logged-in
  account.

Without `temperature`/`seed`, the answers vary between runs: the translation
cache keeps what was accepted, and output comparisons still use `--images ocr`.
The cache key of `claude_cli` is `claude_cli:<model>`; that of Ollama is the
bare model name.

## Configuration

```json
{
  "extends": "default",
  "offset": "auto",
  "engine": {"name": "docling", "params": {"table_mode": "accurate"}},
  "services": {"llm": {"provider": "ollama", "translate": "claude_cli"},
               "ollama": {"model": "gemma:gen"}, "images": {"mode": "auto"}},
  "report": {"level": "review"},
  "steps": {
    "measure_fonts": {"params": {"threshold": 0.05}},
    "move_boxes": {"enabled": false}
  }
}
```

- `extends`: base config (name in `configs/` or path relative to the file).
- `steps` as an **object** changes steps of the base and keeps its order; as a
  **list** (`[{"name", "enabled", "params"}]`) it replaces list and order.
- `engine`, `services` and `report` are merged with the base.
- `report.level`: `review` (default: only `[REVIEW]` entries, plus the detail
  lines of an entry ending in ":") or `all`. Regression tests compare the full
  report, without this filter.
- The command line wins over everything. `pdf2md config ...` prints the final
  config.
- Per-book configs (offset, font threshold, disabled steps) go in
  `configs/<book>.json` with `"extends": "default"`.

**`docling` engine parameters:** `table_mode` (`accurate`/`fast`),
`do_cell_matching`, `images_scale` (2.0), `num_threads` (8), `device` (`cpu`),
`picture_area_threshold` (0.003; Docling's default 0.05 leaves small figures
without description in `model` mode), `recover_missing_images`,
`rescue_empty_pages`, `rescue_min_chars` (40), `per_page_on_mismatch`,
`checkpoint_out`, `checkpoint_in`.

**Services:**

| Key | Default | Purpose |
|---|---|---|
| `llm.provider` | `ollama` | provider of every use without its own: `ollama` or `claude_cli` |
| `llm.images` / `llm.text` / `llm.translate` | `""` | provider of that use (`""` = `llm.provider`) |
| `ollama.url` | `http://localhost:11434` | |
| `ollama.model` | `gemma:gen` | vision/text model |
| `ollama.retries` | 3 | retries, waiting 5 s and 15 s |
| `ollama.timeout` / `max_tokens` | 120 / 2500 | |
| `claude_cli.command` | `claude` | executable on the PATH, or full path (`~/.local/bin` is also searched) |
| `claude_cli.model` | `sonnet` | alias or full model name (`claude --model`) |
| `claude_cli.retries` | 2 | retries, waiting 5 s and 15 s |
| `claude_cli.timeout` | 300 | seconds per call, process start included |
| `claude_cli.effort` | `""` | `""` = CLI default; `low`, `medium`, `high`, `xhigh` or `max` |
| `images.mode` | `auto` | `auto`, `ocr` or `model` |
| `images.min_ocr_letters` | 40 | fewer legible letters = drawing |
| `images.min_triage_score` | 0.8 | OCR score for a line to count |
| `images.min_ocr_agreement` | 0.5 | share of OCR words the transcription must contain |
| `images.min_transcription` | 30 | shorter transcription = caption (keeps the image) |
| `glossary.*` | see `pdf2md steps` | weights and limits of the glossary extractor |

### Steps (default order)

| Step | Phase | What it does |
|---|---|---|
| `read_bookmarks` | pre | PDF bookmarks (title, level, page) |
| `detect_repeated_lines` | pre | finds watermarks and running headers |
| `detect_side_tabs` | pre | finds rotated side tabs |
| `read_pdf_text` | pre | running PDF text (check for joins and warnings) |
| `collect_images` | process | images embedded in the PDF: inventory, pre-triage (keep / discard / doubt), the user's decisions, names |
| `split_jumped_text` | process | splits a Docling item that merged blocks of different columns |
| `detect_title_banners` | process | headings drawn over images; real text covered by a figure (re-inserted or recovered) |
| `handle_figures` | process | each figure: heading, ornament, page number, drawing or transcription |
| `mark_boxes` | process | marks the text of floating boxes |
| `clean_characters` | post | index leaders and font icons |
| `remove_repeated_lines` | post | removes watermarks and running headers |
| `remove_side_tabs` | post | removes side tabs |
| `measure_fonts` | post | font size of the headings |
| `fix_heading_levels` | post | heading levels; fake headings and labels |
| `insert_missing_headings` | post | bookmark headings the engine lost |
| `rebuild_roll_tables` | post | roll tables that became lists |
| `warn_misaligned_tables` | post | warning only: misaligned table |
| `warn_unrecognized_tables` | post | warning only: table read as text |
| `move_page_markers_out_of_tables` | post | page marker leaves the middle of a table |
| `table_section_rows` | post | merged cell repeated across a row becomes bold |
| `join_hyphenation` | post | hyphenated words |
| `collapse_blank_lines` | post | at most one blank line |
| `join_split_list_items` | post | list item split in two |
| `join_split_paragraphs` | post | paragraph split by a page/column break |
| `warn_missing_text` | post | warning only: PDF text missing from the Markdown |
| `box_callouts` | output | marked boxes become callouts |
| `move_boxes` | output | takes a box out of the middle of a sentence (with the model) |
| `warn_out_of_order` | output | warning only: text out of reading order |

Translation steps (`configs/translate.json`, `translate` command):

| Step | Phase | What it does |
|---|---|---|
| `split_segments` | post | Markdown → translatable segments; protects inline markup; `pages` |
| `glossary_lookup` | post | loads the TSV and finds the terms in each segment |
| `translate_direct` | post | segments made only of terms and numbers, without the model |
| `translate_model` | post | the rest, in batches, through the model (`services.llm.translate`); checks and retries; cache |
| `check_translation` | post | final check; failure → back to English with `[REVIEW]` |
| `assemble_translation` | output | puts the markup back; optional side-by-side file |

## Step rules

Every threshold below is a step parameter (`pdf2md steps` lists them with their
defaults); the measured values behind each one are in the step's docstring.
Matched words and quoted examples are in Portuguese, as in the books.

### Headings from bookmarks (`read_bookmarks`, `fix_heading_levels`, `insert_missing_headings`)

- Level = bookmark depth − base level + 1. **Base level**: the shallowest depth
  with at least 3 bookmarks (skips "Capa", file name etc. at the top of the tree).
- Heading × bookmark comparison (`text.similar`): ignores accents, punctuation
  and the `⟦Qn⟧` mark; ignores trailing numbers ("ABYKOS 4 (12)" = "Abykos");
  accepts a prefix if the shorter has ≥ 60% of the longer ("Androide" ×
  "Androides" yes, "Golden" × "Golden City Brewery" no); accepts a suffix ("de
  Liderança" × "Vantagens de Liderança"); otherwise similarity ≥ 0.88.
- `[bracketed]` bookmarks are sidebars (boxes).
- A heading repeated at the top of the next page (continuation header) is
  removed.
- `insert_missing_headings` adds bookmark headings the engine lost; headings
  without a page are skipped.

### Fake headings and labels (`headings.is_fake_heading`, `headings.is_label`)

Become **plain text**: table headers (`headings.TABLE_KEYS`: "d20 Efeito",
"Carta Resultado", "Valor", "Pen."...), prices (`$400`), number-only lines,
profile lines ("Movimentação:", "Atributos:"), attribute lines with 3+
"Abbr number" pairs ("For 5, Des 4, Con 1..."), short codes ("ND 1/4").
Exception: "Bônus **De** Cobertura" is a real heading.

Become **bold**: labels ending in ":" with up to 4 words ("Habilidades
Especiais:") and labels with a numeric value or short code ("Nível de Medo: 4",
"FEAR LEVEL: 2"). "Tabela 1-2: Raças" is **not** a label.

**Part label** (`fix_heading_levels.join_part_labels`): "PARTE 2:" (bold or
plain) followed only by blank lines and a heading is joined to it:
`**PARTE 2:**` + `# PERSONAGENS` → `# PARTE 2: PERSONAGENS`. Words in
`part_label_words` (PARTE, PART, CAPÍTULO, CHAPTER, LIVRO, BOOK) + Arabic or
Roman number + ":". Without ":" nothing is joined.

### Headings from font size (`measure_fonts`, `pdf/fonts.py`)

Used for headings not in the bookmarks, and for everything when the PDF has no
bookmarks.

- Each heading's size = effective font size of the PDF span with the same text
  (pypdf `visitor_text`, same page ±1).
- With bookmarks: size → level is calibrated by voting on the headings that are
  in the bookmarks.
- Without bookmarks: ranking of the sizes of the **headings** detected by
  Docling only (all text would turn drop caps and page numbers into levels).
  Close sizes (< 4%) are grouped; only groups with ≥ `measure_fonts.threshold`
  (3.5%) of the headings get their own level; rare ones inherit the nearest
  group's level.
- A heading outside the bookmarks cannot take a level the bookmarks cover: it
  goes one below the last bookmark heading.
- **Chapter opening without bookmark**: "CAPÍTULO"/"CHAPTER" and/or a lone
  number at the top of the page, right before the heading → `#`.
- No clue at all: level relative to the previous heading, `[REVIEW]`.
- The font-only mode is approximate (see [Known limitations](#known-limitations)).

### Figures detected by Docling (`handle_figures`)

Triage prompt (`PROMPT_TRIAGE`): the model transcribes the text of the image or
answers DRAWING; it is told to ignore words cut at the edges.

| Case | Result |
|---|---|
| Smaller than `min_side_px` (48 px) or `min_page_area` (0.3% of the page) | ignored (ornament) |
| Longest side ≤ `page_number_max_side` (200 px) and the only real PDF text in it is the printed page number | ignored (drawn page number) |
| Box-frame ornament (below) | ignored |
| Contains real PDF text (see [Figure reading](#figure-reading---images-autoocrmodel-visionreaderimagereader)) | **never** transcribed: stays as a drawing |
| Not described by Docling | sent to the model (`services.llm.images`) |
| DRAWING, empty, < `services.images.min_transcription` (30 chars) or only fragments | **image saved** (when in doubt, keep) |
| Real transcription | the text replaces the image in place; a kept embedded image under the figure stays, above the text |

- "Only fragments": < 5 words, or > 50% of words with ≤ 3 letters, or lines
  averaging < 12 characters (ends of text flowing around the illustration).
- **The file of a drawing** comes from the embedded image under the figure
  (see [Images](#images-collect_images-handle_figures-export)); the Docling crop
  only when there is none. The same crop repeated → one file.
- Docling's description is removed from the figure (otherwise "DRAWING" shows up
  in the output); export uses `include_annotations=False`.
- **Box-frame ornaments** (`frame_ornament`): a figure is dropped when its
  longest side is ≤ `frame_ornament_max_side` (100 px), its centre lies (15 pt
  slack) inside a box background drawn in the PDF (`pdf/drawing.background_boxes`)
  and OCR reads ≤ `frame_ornament_max_letters` (2) letters. Without a background
  box or without OCR, nothing is decided (the image stays).

### Images (`collect_images`, `handle_figures`, export)

The image embedded in the PDF is the source; Docling says where it goes. Code:
`pdf/images.py` (inventory), `images/` (pre-triage, review, files, command).

**Inventory** (`pdf/images.Inventory`, pypdfium2): one record per distinct image
stream (id = md5 of the raw stream bytes), with every place it is drawn (page,
box, matrix, drawing order); forms are read recursively and their matrices
composed. The whole PDF is always listed (under 1 s per book), so repeats and
names do not depend on `--pages`. Pixels are the stored ones, never resampled:
pdfium decodes them (pdfium's own render resamples, 4109×2752 → 4109×3118), the
alpha comes from the `/SMask` read with pypdf (Flate, JPEG or 1/16-bit), and the
orientation of the first use is applied by exact transposition (mirror, 90°
turns; checked against the pdfium render of the page). An image tilted by
another angle stays upright.

**Pre-triage** (`images/triage.py`): `keep`, `discard` or `doubt`, with the
reason; the first rule that applies wins. Thresholds measured on the hand triage
of six books (841 images, 450 kept; `tools/measure_images.py`):

| Rule (parameter) | Decision | Kept × discarded caught |
|---|---|---|
| shortest side < 120 px (`min_side_px`) | discard "small"; **doubt** if 60–119 px, cut-out (≥ 15% transparent), with contrast and on < 3 pages | 17 × 137 (doubt: 9 × 9) |
| < 20% of the image on the page (`min_visible_share`) | discard "off the page" | 0 × 10 |
| on ≥ 3 pages (`max_repeat_pages`) | discard "repeated" | 0 × 47 |
| longer than 4:1 (`max_aspect`) | discard "band" | 0 × 10 |
| grey deviation < 18 (`min_contrast`) | discard "low contrast" | 0 × 141 |
| ≥ 95% of the pixels with the median grey (`max_uniformity`) | discard "uniform" | 0 × 137 |
| ≥ 80% covered by images drawn later (`covered_share`) | discard if full page, else **doubt** (montage base?) | 2 × 45 |
| ≥ 30 characters of PDF text over **opaque** pixels (`min_text_opaque`): | | |
| — box ≥ 1.5 pages (`spread_box_share`) | keep "spread" | 2 × 0 |
| — full page (`full_page_share` 0.95) | discard "page background" | |
| — text runs cover ≥ 12% of the box (`box_paper_text_cover`) | discard "box paper" (keep if cut-out) | maps ≤ 0.07, box papers 0.15–0.38 |
| — else | keep "labels": a render with the text is linked | |
| otherwise | keep "illustration" | |

Text around a cut-out figure does not count (it falls on transparent pixels): the
old rule ("text in the box") lost 59 cut-outs. Result on the six books: **442 of
the 450 kept images found (98.2%; the old step found 77%), precision of `keep`
95.8%**; the 8 losses are small publisher logos. The rules were found on these
same books: the new books (Players Introduction, Lago Crater) are checked as
they get labelled.

**Review** (`--image-review`, `images/review.py`): `auto` (default) accepts the
pre-triage; `doubt` images are kept and listed as `[REVIEW]`. `pdf2md images
review` (or `convert --image-review manual|doubt`, which then stops before
Docling) writes `<name>_review/`: `keep/`, `doubt/`, `discard/<reason>/` with a
preview named after the image, `_manifest.csv` (the `note` column may be filled
in) and contact sheets `_sheet_keep_NN.jpg`. The user deletes junk or moves
files between the folders, **never renaming them**; the next conversion (or
`images extract`) reads the folder: under `keep/` or `doubt/` = kept, under
`discard/` or deleted = discarded. The decisions go to
`<name>.image-decisions.json`, keyed by image id, and are reused by every
reconversion; `images review` then lists only new images (`--all`: all). An
unchanged folder gives the pre-triage. A folder that exists is never rewritten.

**In the text** (`handle_figures.match_image`, `docling_export`):

1. Docling figure × embedded image **by overlap of the boxes** on the page: a
   candidate covers ≥ 50% of the figure or has ≥ 50% of its visible box inside
   it (`match_min_cover`). Orientation and badly cut crops no longer matter.
2. Two or more candidates mostly inside the figure (`montage_piece_cover` 0.8)
   and none filling it alone (`montage_single_cover` 0.85): **montage**, a
   render of the figure area is linked and the pieces are saved unlinked.
3. One image: the original; reason `labels` → render of the image area with the
   PDF text, the clean original saved unlinked; `spread` → render of the part
   on the page (`p047-01_page`).
4. No candidate: the crop, a pdfium render of the figure box at `crop_scale`
   (Docling's page images paint some soft-masked images over black), with the
   reason in the manifest ("only discarded
   images under it (low contrast, uniform)", "no embedded image under it
   (vector art or text)").
5. A second Docling figure over an image already placed on the page (Docling
   split one illustration) is dropped.
6. A figure transcribed by the image reader keeps the kept image under it,
   above the text (a map whose labels OCR reads is not lost).
7. Kept images with no Docling figure (and not inside a figure in the output)
   go through the image reader (text → transcription) and are placed **after
   the nearest text item above them in the same column**; at the top of a column,
   after the last item before it; paragraphs that continue (no final
   punctuation) are passed, so `join_split_paragraphs` is not blocked. Nothing
   in the column: end of the page + `[REVIEW]`; top of the page: start of the
   page block.

Only image links and their place change the Markdown; the text stays identical
(checked by `tests.test_regression_fake_docling`).

**Files** (`images/files.py`, `images/encode.py`): one file per distinct image,
linked as many times as it appears; named by the printed page of the first use
and the drawing order (`p047-01`; pages before page 1: `p000a`, `p000b`), stable
between conversions and the same names as the review folder. Renders:
`p047-01_labels`, `p047-01_page`, `p047-montage-01` (scale `render_scale` 3);
crops `p047-crop-01`; rescued page `p047-page`. Format (`image_format`):

| `image_format` | Rule |
|---|---|
| `webp` (default) | WebP with loss, `webp_quality` 92, alpha without loss; one extension |
| `preserve` | JPEG with no mask drawn as stored: the original bytes (`.jpg`); mirrored/turned: DCT blocks moved without decoding (jpeglib), checked against the decoded image; everything else, renders, crops: WebP lossless |

Lossless keeps the JPEG noise exactly: 6–18× the JPEG. A per-image choice (`images extract --only
NAME --image-format ...`) goes to the decisions file.

**Manifest** `<name>.image-manifest.json`: per file the kind (original, labels,
page, montage, crop), image id, page, box, scale, format, rule, whether it is
linked, decision and reason. **`pdf2md images extract`** redoes every file (or
only `--only` names) from it, without Docling and without touching the text:
only the links of renamed files change (`.webp` ↔ `.jpg`), the Markdown is
checked to be otherwise identical and kept as `.bak`; crops are redone as a
render of Docling's box at `crop_scale` (2). Conversions without a manifest are
not handled (Roadmap).

### Floating boxes (`mark_boxes`, `box_callouts`)

Conservative: missing a box changes nothing; a false box wraps main text in a
callout. Text is **not moved** here.

A group of text items becomes a box if:

- it lies **entirely** inside a background image (neither tiny nor full-page);
  with overlapping images (shadow + paper), the **largest** counts; **and**
- it has ≥ `mark_boxes.min_chars` (150) characters (excludes title strips); **and**
- the **first** item is a short heading, in a font family different from the
  body or marked as a heading by Docling (the body of a box uses the same font
  as the main text; only the title differs); **and**
- the items are **contiguous** in reading order (no main text in between);
- **or** it contains the title of a `[bracketed]` bookmark.

The `⟦Qn⟧` mark goes at the **end** of the item text (at the start it would
disturb heading and table detection); `text.normalize`, `headings.is_label`,
`headings.is_fake_heading` and `text.similar` ignore it; `box_callouts` and the
report remove it. `box_callouts` joins a title split in two at the start of the
box ("## O EFEITO" + "## MORGANA" → `> [!note] O EFEITO MORGANA`) when both
parts are uppercase and ≤ 40 characters.

### Boxes that split sentences (`move_boxes`)

- Candidate: running-text paragraph A **without** final punctuation, followed by
  one or more callouts (and page markers) and by a paragraph B starting in
  lowercase.
- For each candidate the model is asked (`PROMPT_CONTINUITY`) whether B
  continues A. Only `YES` moves: A+B are joined (no space if A ends in a
  hyphen) and the callout(s) go right after. Empty, `NO` or anything else:
  nothing changes. Everything goes to the report.
- At most `move_boxes.max_queries` (40) per conversion; an error here does not
  stop the conversion. `max_tokens` = 400 (with 10, `gemma:gen` answers empty).
- The page marker that was between the box and B goes after the box.

### Tables (`rebuild_roll_tables`, `table_section_rows`, `warn_misaligned_tables`, `move_page_markers_out_of_tables`)

- `rebuild_roll_tables`: short header ("d20 Efeito", or "Valor" + "Habilidade"
  on two lines) + items `- N text` → 2-column table. Handles a real heading
  between the two header halves (it goes above), continuation lines (lowercase),
  shifted values ("- 11" alone + text in the next paragraph; a loose value at
  the end), sub-rolls "Role 1d6:" in the same cell with `<br>`, playing cards
  (Dois…Ás, Curingas). Always `[REVIEW]`.
- `table_section_rows`: a row with the same text in every cell (merged cell in
  the PDF, "Corpo a Corpo - Leves") → bold in the first cell.
- `warn_misaligned_tables`: **warning only**: numeric column with many empty
  cells, or two numbers in a cell ("49 50"). Fixing would mean inventing values.
- Page markers that fall inside a table go after it.

### Unrecognised tables (`warn_unrecognized_tables`)

Changes nothing. Warns per page when there is:

- a line (without `#`, `-`, `*` or `:`) of 2 to 10 words with 2+ known column
  names (`COLUMN_WORDS`: custo, peso, tamanho, manob, vel, resistência…), at
  least 40% of the words; or
- 3+ loose values on their own lines ("2", "$400", "- 19 km/h", "11 (2)").

Known false positive: back-of-book indexes.

### Hyphenation (`join_hyphenation`)

"deser-" + "tam" across paragraphs/items, and "bra- vamente" inside a line.

### Automatic offset (`pdf/offset.estimate_offset`)

- Sample of ~37 pages between 5% and 95% of the PDF. On each, `extract_text`
  lines made only of a 1–3 digit number vote for `PDF page − number` (only
  differences 0 to 59).
- Offset = most voted difference. "Divergent" = a page with a number where no
  candidate matches the chosen offset; listed by `profile` and as a warning.
- No numbers found: `auto` stops and asks for the offset by hand.

### Watermarks and running headers (`detect_repeated_lines`, `remove_repeated_lines`)

Detection in the PDF (sample of up to 60 pages; PDFs under 10 pages are not
analysed), per text line grouped by height (`pdf/text.lines_with_position`),
4 to 80 characters, digits replaced by `#`:

| Type | Criterion | Removal in the Markdown |
|---|---|---|
| watermark | on ≥ `watermark_min` (80%) of the pages | from anywhere in the line (flexible spaces, case-insensitive); a line left empty (or only `##`) goes |
| running header | on ≥ `header_min` (35%) of the pages **and** ≥ 80% of occurrences at the same page height (`height_tolerance` 2%) | whole line only; **never** a heading, nor a line followed by a heading (opening "CAPÍTULO 3" + "# Magia"); an equal heading is kept and becomes `[REVIEW]` |

- Never candidates: pure numbers, text with dice (`d6`), with `: N` or ending
  in `:` (profiles).
- Report: `[REVIEW]` with the text and how many times it was removed; for a
  watermark the text is **not** repeated (it holds the buyer's name/e-mail),
  only its length. `mask` replaces e-mails with `<e-mail>` in any shown text.

### Side tabs (`detect_side_tabs`, `remove_side_tabs`)

Chapter tabs on the page edge ("CAPÍTULO 1", "TERRA DE NINGUÉM") are text
**rotated 90°** in the PDF (text matrix with `a = 0` and `b ≠ 0`). They change
every chapter, so they do not reach the running-header threshold.

- Tab = rotated text, 3 to 60 characters, on **3 or more pages**
  (`detect_side_tabs.min_pages`); rotated credits appear on 1–2 pages.
- Only a **whole line** equal to the tab **of that page** is removed (also as a
  heading or in bold).
- A heading is removed only if there is **no** PDF bookmark with the same text
  on that page (chapter opening), and not when it **ends a split heading**: the
  heading line right above plus it are contained in a bookmark of the page
  (`keep_bookmark_parts`; "REGRAS DOS" + "CAMPOS DE CAÇA"). Being contained in a
  bookmark alone is not enough ("SAVAGE WORLDS" is in many bookmarks).
- Every removal goes to the report.

### Odd characters (`clean_characters`)

| Sequence | What it is | Treatment |
|---|---|---|
| `�����` (3+ U+FFFD, sometimes after ``) | table-of-contents leaders | one space |
| ``, `` | list bullet icon | removed |
| `` | icon before a skill | removed |
| ``, `` and other C0/C1 control codes | icons and separators of special fonts | removed |
| lone `�` | lost letter (unknown which) | **kept** and listed as `[REVIEW]` (up to 20 examples) |

Double spaces created by removal are reduced, except in table rows.

### Profile (`profile` command)

pypdf only, seconds. Shows: pages and size; bookmarks per level, how many in
brackets and a sample of the tree; estimated offset and divergences; body font,
families and sizes larger than the body (heading candidates); images per page,
full-page backgrounds and almost textless pages; repeated text that will be
removed; a suggested command and excerpts for a quick test (one with a box, if
there is a bracketed bookmark).

### Model retries (`llm/base.py`)

`services.ollama.retries` = 3 and `services.claude_cli.retries` = 2, waiting
5 s and 15 s, for images (`describe_image`) and text. Image description done
**by Docling** (`PictureDescriptionApiOptions`) does not go through it.

### Headings over images (`detect_title_banners`)

Many chapter and section headings are drawn over art; Docling treats the strip
as a figure and the heading disappears. A heading never mixes real text with
text read from the image:

1. **Real PDF text inside the figure box**, read with pypdf, without running
   header, watermark or page number lines. It becomes a heading only if:
   - up to 60 characters and 3 lines;
   - it does not start in lowercase nor end with sentence punctuation;
   - Docling has not exported it yet;
   - without a bookmark, it is not a fake heading and does not end in a number
     (`refuse_trailing_number`: "Montante 5 shins", "Criação, p.117" are table
     rows and margin references; "CAPÍTULO 1", "PARTE 2" are accepted).

   Lines are read with `figure_lines`: a span identical to another at the same
   position (≤ `duplicate_tolerance`, 1 pt) is dropped (outline + fill drawn
   twice), and spans with the same x keep drawing order, glued without extra
   space.

   With more than 5 lines or 120 characters the figure is a box or a speech
   balloon: nothing is done and OCR is not used. With several lines, OCR only
   serves to drop text **hidden** under the art.
2. **Figure without any PDF text → OCR (rapidocr).** The text must be short,
   sharp (score ≥ 0.9) and not a quote, and either the same banner (size ±8%)
   repeats in 3+ figures, or the text matches a bookmark of the page. Without a
   bookmark the banner must also be wide (width ≥ 2.5 × height,
   `min_aspect_without_bookmark`) and the text cannot start in lowercase nor
   contain a hyphen (excludes signs and square logos that repeat).

The figure is replaced by the heading. The level comes from the bookmark when
there is one; otherwise from the banner size (≥ 10% of the page `#`, smaller
`##`); `fix_heading_levels` still adjusts it. Every heading found goes to the
report. Without rapidocr/onnxruntime, only the OCR part is off.

**Half a heading:** if the figure box covers only the first line of a heading
Docling already exported on the page ("ARQUÉTIPOS DO" of "ARQUÉTIPOS DO VELHO
OESTE"), the piece does not become a heading. Only an exported **heading**
(`section_header`/`title` item) counts, not any text that starts the same way.

### Figure reading: `--images auto|ocr|model` (`vision/reader.ImageReader`)

Each figure goes through, in order:

1. **Title banner** (above): becomes a heading.
2. **Real PDF text covered by the figure**: PDF lines inside the box that Docling
   did not export come from the PDF, never from a transcription.
   - **Re-inserted into the paragraph** when the PDF shows where they were
     (`splice_into_items`): the `splice_context` (20) compact characters before
     and after them in the PDF text appear glued in a single Docling item (the
     gap); or the piece is the end of an item without final punctuation and
     starts in lowercase; or the start of an item that starts in lowercase.
     `[REVIEW]` with the insertion point.
   - **Recovered right below the image** when they have no sure place
     (captions, balloons, margin notes). With 40+ real letters, paragraphs are
     split by final punctuation plus indent, vertical jump, column change (the
     line goes up) or a short uppercase line (which becomes `##`); with fewer,
     one plain text line. `[REVIEW]`.
   - A figure with 40+ real letters, or with any line re-inserted or recovered,
     **never** goes to OCR/model for transcription: it stays a drawing.
   - "Already exported": the (compact) line is in the text of an item of the page
     or of a table row (cells joined). A short line (< `min_exported_match`, 15
     chars) must equal a whole item or table row, lie inside the box of an item
     that has it, or appear glued to a long neighbour already exported.
   - Reason: a model "transcribing" swallowed text changes values ("concede" →
     "fornece", "$500" → "100 moedas").
3. **Image without real text**, according to `--images`:
   - `auto` (default): OCR triages. Under 40 legible letters it is a drawing and
     the model is not asked. Otherwise the model transcribes and OCR checks it:
     if under 50% of the OCR words are in it, `[REVIEW] … possible hallucination`.
   - `ocr`: the model is never used (not even by `move_boxes`). An image with
     text is transcribed by OCR and marked for review. OCR misses accents and
     stylised fonts.
   - `model`: every figure goes to the model. With the `ollama` provider for
     the images, Docling sends them (`do_picture_description` is on only in this
     mode); with another provider, Docling only calls an OpenAI-compatible URL,
     so its description is off and the image reader sends each figure itself.

### Text of different columns in one item (`split_jumped_text`)

Docling sometimes merges into one item the signature at the foot of a column and
the paragraph at the top of the next ("- Broktar Hellpipes, anão bardo O povo
mais numeroso em Arton…"). The item is split into two paragraphs (text
unchanged) when:

- the PDF text inside the item box is exactly the **start** of the item, with
  ≥ `min_rest` (40) compact characters left over;
- the rest starts, in the PDF, **above** the top of the box (`min_rise`, 6 pt):
  reading went up to another column;
- the dominant font (name with style, by characters) of the box differs from
  the rest's (`font_sample`, 100 chars): italic signature × body.

Each split goes to the report as `[REVIEW]`.

### Split list items (`join_split_list_items`)

- Docling sometimes splits an item in two "- " ("- Armadura +4: A barata tem
  uma" + "- concha dura.").
- An item starting in **lowercase** is joined to the previous one when that one
  has ≥ `min_item_length` (15) characters and ends in a letter, digit or comma,
  with the same prefix (`- ` or `> - `) and outside a box mark.
- An uppercase next item is **not** joined ("…, ou" + "Escolher uma Vantagem"
  are different options).
- Same PDF check as split paragraphs (below); joins and refusals go to the
  report. Runs before `join_split_paragraphs`.
- **Uppercase continuation** (`uppercase_continuation`, **off** by default):
  also joins when A is "Name: text" without final punctuation and B starts in
  uppercase, has ≤ `uppercase_max_length` (40) characters, no ":" and ends with
  a full stop; same PDF check; own list in the report. Turn on with
  `--set join_split_list_items.uppercase_continuation=true`.

### Split paragraphs (`join_split_paragraphs`)

Joins A + B when:

- A is a plain paragraph (no heading, list, table, box, image, marker) **or a
  list** whose last item was left open, with 30+ characters in the last line;
- A ends without final punctuation (letter, digit or comma);
- B is a plain paragraph starting in **lowercase**;
- only blank lines or page markers lie between them;
- both are in the same box (`⟦Qn⟧`), or both outside boxes;
- **PDF check** (`pdf/text.neighbors_in_pdf`): the last 20 compact characters of
  A must appear in the PDF text followed, within 250 characters, by the first 20
  of B. Without that, no join (text placed out of order by the engine would
  otherwise be glued).

Skipped page markers go **after** the joined paragraph: the cited page becomes
the one where the paragraph starts. Every join (`…end of A ⟂ start of B…`) and
every refusal goes to the report.

**Position check** (`position_check`, **off** by default): only when the text
check fails. A is the lowest line of its column (among lines of the same font
and size; `position_tolerance` 2 pt) and B the highest of the **next** column:
same page, A on the left half and B on the right; or next page, A in the last
column (or a single-column page) and B in the first. Same font name and size.
Own list in the report ("confirmed by POSITION"). Turn on with
`--set join_split_paragraphs.position_check=true`.

### Missing PDF text warning (`warn_missing_text`)

Changes nothing (reads a copy of the pages). Compares, page by page, the PDF text
lines (pypdf `extract_text`, stored by `read_pdf_text`) with the compact
Markdown of the surrounding pages (`page_window` ±3: a table that crosses pages
is exported whole on the first one).

- Each line is covered by the longest runs of consecutive words found in the
  Markdown; a run under `min_match` (12) compact characters does not count.
- Uncovered consecutive words, across lines, form a missing span. Characters that
  belong to a 12+ character piece present in the Markdown are discounted (words
  glued by the PDF).
- Warns `[REVIEW] PDF text missing from the Markdown (N chars)` with the start
  of the span if ≥ `min_missing_chars` (30) remain; at most `max_review_items`
  (40) lines, plus a summary line.
- Never in the warning: watermark or running-header lines (personal data), side
  tabs, lines repeated on `repeat_pages` (3) pages of the excerpt, text drawn
  twice (outline + fill).
- Known false positives: indexes and table rows whose columns Docling read in
  another order.

### Out-of-order text warning (`warn_out_of_order`)

Changes nothing (reads a copy of the pages). Runs in the `output` phase, after
`move_boxes`, so it does not warn about a sentence the model already rejoined; a
callout header counts as a heading and the body is read without `> `. Each
Markdown block (paragraph line, list item, heading; not tables or images) with
40+ compact characters is looked up in the pypdf text of its page (±1). If what
comes right before its start in the PDF is the end of the previous block (or of
the two previous ones, for short lines), it is in order. Otherwise:

1. **Pieces of the same span swapped**: the end of the block itself
   (`min_self`, 12 compact chars) comes right before its start in the PDF.
2. **Sentence continues elsewhere**: another block, within `scan_blocks` (80)
   blocks, ends without final punctuation right before it in the PDF. A block
   starting in uppercase only counts if it comes after the other and the other
   does not end in an all-caps word (credits, headings).

The block start and the other block's end must appear only once in the window;
table rows are ignored (pypdf order in them is not reliable). Not caught: text
that pypdf itself reads in the wrong order (needs coordinates), and a sentence
cut by a table.

## Glossary and translation

### Glossary (`glossary` command, `pdf2md/glossary/`)

Builds **one glossary** (`glossary/glossary.tsv`, outside git) of official
translations from pairs of books that exist in both languages, both already
converted by the package. Pairs are listed in a JSON (`glossary/pairs.json`:
`label`, and for `en` and `pt` the `md`, `pdf` and `offset`; paths relative to
the JSON).

**The file** (`table.py`): columns `en pt variants class gender status
confidence source note`; header required, in any order; `#` comments.

- Manual statuses, **never changed** by the extractor: `reviewed` (made or
  approved by hand; default for a row without status), `keep` (do not
  translate; `pt` = `en`) and `rejected` (wrong automatic pair: does not come
  back and the translator ignores it).
- Automatic statuses, **regenerated on every run** from all pairs: `official`,
  `proposed` and `divergent` (options separated by ` | `; never sent to the
  model). If the extractor finds another translation for a manual row, it goes
  to the report.
- `variants`: `en=pt` inflections separated by `;` (`Marshals=Delegados`).

**Maintenance by hand.** The translator reads the TSV as it is: editing does not
require running the extractor (only adding or changing book pairs does).

| I want to... | I do |
|---|---|
| approve a `proposed` (e.g. Fighting = Lutar) | status → `reviewed` |
| fix an automatic row | fix `pt` and status → `reviewed` (left `official`, the next run undoes it) |
| discard a wrong pair | status → `rejected` (do not delete: a deleted row comes back) |
| settle a `divergent` | keep only the right option in `pt`, status → `reviewed` |
| add a term | new row with `en` and `pt` (no status = `reviewed`) |
| not translate (proper name, "Buffalo Bill") | row with status `keep` (`pt` may be empty) |
| right plural in direct translation | `variants` (`Edges=Vantagens`); without a variant the plural goes to the model |

Review order: `proposed` of classes `stat` and `skill` (they appear in every stat
block), then `divergent` and the `[REVIEW]` lines of `glossary.report.txt`.
After editing, run `translate` again: thanks to the cache, only segments using
changed terms go back to the model. File errors (unknown status, empty `pt`,
non-numeric confidence) stop the run with the line number.

Review criteria:

- wrong pair → look for the translation in the PT book and fix it
  (`reviewed`), otherwise `rejected`;
- correct but generic heading ("Using Miracles", "Background", "Monsters") →
  `rejected`, because every `reviewed` row is enforced in running text too;
- proper name equal in both languages → `keep`;
- conflict between editions (Deadlands SW/Reloaded × SWADE) → the `reviewed` row
  of the current edition wins, the old one goes to `note` ("Deadlands SW: …");
- in doubt → stays `proposed` with `[REVIEW]` in the note.

Cautions: (1) running the extractor **rewrites the file** sorted by class and
term and **drops `#` comment lines** (use the `note` column, which is kept);
(2) edit in a text editor (VS Code): Excel tends to save in another encoding or
separator and breaks accents and columns.

**Why not by position:** the editions come from different publishers and
countries (extra content, different order, revisions), and each one sorts closed
lists (Edges, Hindrances, Powers, Skills) alphabetically in its own language.
Headings come from the converted **Markdown**, because some bookmark trees are
shallow.

**How it works** (every weight and limit is a `services.glossary` parameter):

1. **Sections** (`sources.py`): heading, level, printed page and body of each
   Markdown heading. A "Requisitos:" that became a heading goes back to the body.
   Spelling (`recase`): a bookmark on the same page (±2) with the same name gives
   the spelling (up to 2 icon letters in front allowed; never part of a longer
   heading); an uppercase heading without bookmark takes the most frequent
   spelling in running text.
2. **Content matching** (`content.py`), in any order, inside a relative position
   window (`max_drift` 0.12): body anchors (dice, modifiers, numbers, no page
   references), "Label: value" lines, learned parenthesised tags ("(Smarts)" =
   "(Astúcia)", after 2 pairs), composition ("Improved Dodge" contains "Dodge" →
   the pair contains "Esquiva"; positive evidence only), length, cognates. Only
   the best of the row **and** of the column is accepted, with margin
   `content_min_margin` over the second, counting already matched candidates
   (never match by elimination). At the end, each pair is re-scored with what
   was learned.
3. **Gaps** (`align.py`): the monotonic chain of content pairs bounds the gaps;
   1 heading on each side = pair by elimination; more = sequence alignment
   inside the gap. Both only produce `proposed`.
4. **Stat blocks** (`stats.py`): the core vocabulary (attributes, skills,
   Pace/Parry/Toughness, ranks) is not in headings. In each content-matched pair,
   "Name die" and "Name: number" items with the same values **in the same order**
   (3+ in a row) vote by position; the rest split the vote among items of the
   same value; the first item of the requirements votes by position. Voting runs
   in rounds. A name that is two names/labels glued together stays out.
5. **Terms** (`extract.py`): heading clean-up (list marks, escapes, "3. ", icon
   letter, "Capítulo Cinco:", " Chapter", leading article on both sides: "The
   Agency" = "A Agência" → "Agency" = "Agência"); a heading that is not a term
   goes to the report (sentence, example, more than 8 words, PT in lowercase, PT
   ending in a preposition). `official` = content match with score ≥
   `official_score` and the same number (singular/plural) in both headings.
   Merging across pairs and books: the same translation merges sources; an
   `official` beats different `proposed` ones (they go to the note); without
   `official`, strictly stronger evidence wins (votes/content > elimination >
   order); otherwise `divergent`.

The translator uses only `official`, `reviewed` and `keep` (`proposed` only with
`--include-proposed`): the confidence of `proposed` rows does not separate right
from wrong.

### Translation (`translate` command, `pdf2md/translate/`, `steps/translate/`)

`pdf2md translate book.md` writes `book.pt.md` and `book.pt.report.txt` (and,
with `--side-by-side`, `book.side-by-side.md`, with the original quoted above each
translated piece). Options: `--glossary`, `--pages A-B` (printed pages; output
`book.pA-B.pt.md`), `--model`, `--include-proposed`, `--no-cache`. They are
ordinary pipeline steps (config `translate`, `markdown` engine), so
`--set step.param=V` works.

- **Segments** (`blocks.py`): text is cut at blank lines (separators kept) and
  each piece becomes segments with prefix and suffix (`#`, `- `, `> `, `|`):
  reassembling without translation is **byte-identical**. Page markers, images
  and a lone "2d6+1" never go to the model.
- **Markup** (`protect.py`): emphasis becomes `<b>…</b>`/`<i>…</i>` (the model
  translates inside), links `<aN>text</aN>`; images, code, wikilinks and HTML
  become `<xN/>`. Round trip is identical.
- **Terms** (`lookup.py`): only with the glossary's capitalisation or in all
  caps ("fear" in a sentence is not the power Fear); longest first; English
  plural and variants. A one-word term at the start of a sentence is only a hint.
  Divergent terms do not go to the model (report).
- **Without the model** (`direct.py`): a segment made only of terms, numbers,
  dice, punctuation and connectives (`and` → `e`) is translated by substitution
  ("Pace: 6; Parry: 4"). Two terms glued only by a space form another expression
  and go to the model; so does a plural without a variant.
- **Model** (`model.py`, `translate_model`): batches of the same section (up to
  300 words, 20 items) as a JSON list, with the section heading, the previous
  translated piece (context, not to translate) and only the batch's terms;
  temperature 0, seed 1 (`translate_model.temperature`, `seed`).
  `reasoning_effort: "none"` is mandatory for `gemma:gen` (gemma4 with
  "thinking"): without it the model spends the tokens thinking and answers
  empty. An answer that is not a list of the same length = batch failure (never
  guessed).
- **Checks** (`checks.py`, parameters in `check_translation`): same marks; same
  numbers, dice and modifiers ("século XVIII" = "18th century"); terms required
  with the glossary translation (inflection and contracted article accepted); at
  most 2 common English words; PT/EN length ratio between 0.8 and 1.7 (≥ 12
  words); not returned unchanged (except index entries: only names and numbers).
  Failure → retry with the problem in the prompt → second failure → **the English
  original stays** and the report has `[REVIEW]` with the attempt. Ollama down
  for a batch: the batch stays in English and translation goes on.
- **Cache** (`cache.py`): `.translation_cache/<book>/<model>.jsonl`, key = model,
  prompt version, protected text and the segment's glossary terms. Only approved
  translations are stored; an interrupted run resumes; changing a glossary row
  redoes only the segments that use it.
- **Evaluation** (`tools/evaluate_translation.py`): chrF against the official
  text, only on sections matched by content (headings excluded, since the
  glossary came from the same books). Use it to compare models and prompts:
  translate the same excerpt with `translate --pages A-B` first.

## Test books

PDFs in `sample_pdfs/` (outside git).

| Book | Offset | Bookmarks | Excerpts (PDF) | What it covers |
|---|---|---|---|---|
| Savage Worlds - Edição Aventura (Revisada) | 2 | 793, 6 levels | 21–24, 36–41 | racial ability tables, boxes, box shadows |
| Deadlands - Livro de Regras (SWADE) | 2 | 524, 27 bracketed | 9–16 | 4 boxes, background layers, full-page illustration |
| Deadlands - Compêndio (SWADE) | 2 | 230, 4 levels | — (`post` only) | headings |
| Deadlands - Hell on the High Plains | 2 | 79, 2 levels | 9–16, 17–40 | shallow bookmarks + font, figure missed by Docling, assembled chapter header, page without items |
| Deadlands - The Abominable - Northwest | 2 | — | whole book | image triage: cut-out figures with text around, mirrored images, labelled maps |
| Deadlands - Horror at Headstone Hill | 2 | — | whole book | image triage: handouts, maps turned on the page |
| Deadlands HHH Players Introduction | 0 | none | whole book (8 p.) | images: 22 of 50 drawn mirrored/turned, tilted photos, maps |
| Crônicas do Lago Crater | 1 | — | whole book | images: validation only (not used to tune the rules) |
| Tormenta 20 - Jogo do Ano | 6 | none | 18–28, 145–152, 286–294 | font-only mode, chapter openings, Docling tables, false box |
| Numenera - Descoberta | 1 | 1396, 6 levels (Parts) | 22–30, 94–101, 222–230, 273–278 | Parts in `#`, creatures with level in the heading, tables, misaligned table |
| (Eng) SWADE | 1 | 735, 5 levels | whole book | glossary pair; fewer Docling page breaks than pages |
| (Eng) Deadlands - Rule book (SWADE) | 2 | 69, 2 levels | whole book | glossary pair; shallow bookmarks |
| (Eng) Deadlands - Companion (SWADE) | 2 | 58, 3 levels | whole book | glossary pair; content differs from the Compêndio |
| Deadlands SW - Guia do Xerife | 1 | none | whole book | glossary pair (Marshal's Handbook) |
| Deadlands SW - Guia do Pistoleiro | 1 | none | whole book | glossary pair (Player's Guide) |
| Deadlands Reloaded - Marshals Handbook | 3 | 111, 3 levels | whole book | glossary pair (Guia do Xerife) |
| Deadlands Reloaded - Players Guide | 5 | 140, 3 levels | whole book | glossary pair (Guia do Pistoleiro) |

## Tests

All with `unittest`, from the project root. Regression tests need the PDFs in
`sample_pdfs/` and the reference inputs/outputs in `tests/reference/` and
`tests/golden/` (full book text, outside git); without them they are skipped.

| Command | Time | What it checks |
|---|---|---|
| quick tests (line in [Quick start](#quick-start)) | seconds | config, pipeline validation, Document views, text-under-figure rules, missing and out-of-order warnings, fidelity guards (PDF check on joins, watermark kept out of the report, fake headings and labels), command line, model providers (Ollama retries, Claude Code CLI calls with a fake `claude`, provider per use), glossary and translator. Made-up text only: they run in a clean clone |
| `python -m unittest tests.test_pdf_images tests.test_image_triage tests.test_image_files` | seconds | image inventory on synthetic PDFs (`tests/synthetic_pdf.py`: orientation checked against the render, soft mask, forms, repeats), pre-triage rules, formats (JPEG kept or turned without decoding), names, review folder, placement anchors, `images extract` |
| `python tools/measure_images.py measure [--losses]` | ~5 s | pre-triage × the hand triage in `tests/reference/images/labels.csv` (outside git; `import-labels` makes it): found, precision, losses by rule, per book; `features FILE.csv` dumps the measures to study a rule |
| `python -m unittest tests.test_regression_post` | ~3 min | `post` on 4 books = `tests/golden/post/` (Markdown and report, byte by byte); disabled steps = `golden/options/` |
| `python -m unittest tests.test_regression_profile` | ~30 s | `profile` = `golden/profile/` |
| `python -m unittest tests.test_regression_fake_docling` | ~2 min | whole conversion with the `docling` engine over a **fake Docling** (`tests/fake_docling.py`: document built from real PDF pages, images and boxes; fake deterministic OCR and model) = `golden/fake_docling/`. `PDF2MD_FAKE_CASE=0\|1\|2` runs one case. In the venv with the real Docling, each case runs in a subprocess that hides Docling |
| `python -m unittest discover -s tests -t .` | ~6 min | everything |
| `python -m tests.excerpts [filter] [--images ocr]` | minutes per excerpt | **real conversion** (Docling + Ollama) of the test excerpts, with what to look at in each; output in `tests/runs/`; reviewed by hand |
| `python tools/evaluate_translation.py glossary/pairs.json LABEL TRANSLATED.pt.md A-B` | seconds | translation quality against the official edition |

After an **intentional** behaviour change: run the test, check the diff (the
`.report.jsonl` tells which step wrote each line), rewrite with
`python -m tests.update_golden [post] [profile] [fake N]` and record the reason
in the commit message (and in [Decisions](#decisions) if it is a decision). The
golden files detect change, not error.

**Coverage:** run everything in one process with Docling hidden from the start
(`sys.modules["docling"]` = a module with `_fake = True` and
`sys.modules["docling_core"] = None`) and `python -m coverage run
--source=pdf2md`; the fake-Docling subprocess is not counted. The weakest file
that matters is `steps/process/split_jumped_text.py` (its cases are not in the
fake-Docling books).

**Iterating on real conversions:** create the checkpoint once
(`--engine-set checkpoint_out=true`, preferably with `--images ocr`) and rerun
the steps with `--engine-set checkpoint_in=FILE.docling.json` (seconds to a few
minutes; OCR still runs). Checkpoints of the test excerpts are in
`tests/runs/ckpt/` (outside git). Model answers vary between runs: to compare
outputs, use `--images ocr`. To measure a rule (count a step's changes), use
`--report all` (`tests.excerpts` already does).

## Known limitations

- Recovered images are placed after the nearest text above them; when the text
  flows around them, the place is approximate (within the column).
- Small publisher logos (< 120 px) are discarded (reviewable in the review
  folder); vector art has no embedded image and stays a crop (render of the
  figure box).
- A repeated ornament that Docling takes for a figure (the skull at the end of
  the Compêndio/Livro de Regras chapters, ink stains) is linked as a crop: its
  embedded images are discarded as repeated, but the figure stays.
- Gamebook section numbers drawn over a divider image (Lago Crater) end up
  inside a Docling figure: the number is only in the crop, not in the text.
- Handouts (text over paper, Horror 123) whose text covers more than 12% of the
  image are taken for box paper and discarded (reviewable).
- Boxes that do not start with their title are not detected (cost of the
  conservative rule).
- Boxes stay where Docling read them; they are moved only when they split a
  sentence **and** the model confirms. A box between complete paragraphs stays.
- Text flowing around illustrations may come out of order; it is only warned.
- Multi-column tables taken apart by Docling are not rebuilt; only warned.
- Bookmarks may use names different from the printed headings ("Raça" ×
  "Ancestralidade"): those headings get a relative level and `[REVIEW]`.
- The font-only mode is approximate (31–69% agreement with bookmarks): a real
  heading level can have the same frequency as decorative headings.
- Running headers that change each chapter ("CAPÍTULO UM", "CAPÍTULO DOIS") do
  not reach the 35% threshold and stay in the text.
- The `post` command does not detect boxes, handle images or move boxes (the
  `markdown` engine has no Docling document; use the checkpoint).
- PDF annotations (errata comments) may enter the text as paragraphs.
- Margin columns with art and references stay saved as an image, besides the
  recovered text.
- **Intermittent Docling crash without a message** (exit code 127; with
  `python -X faulthandler`: `Windows fatal exception: code 0xc0000374`, heap
  corruption inside `DocumentConverter.convert`, in native threads). The same
  page converts on the next try. Not the package's fault. If it bothers:
  `--engine-set num_threads=1`, or update docling/onnxruntime/torch.

## Decisions

- **Export the whole document**, not page by page: per page breaks tables and
  repeats headers at page turns. Exception: when Docling's page breaks do not
  match the pages (`per_page_on_mismatch`), each page is exported separately, so
  page markers and bookmark headings land right; a table crossing a page may
  then split.
- **When in doubt, keep the image**: Docling does not describe small figures,
  and discarding everything not described as a drawing loses illustrations.
- **Bookmarks first, font size next, relative level last**: bookmarks are the
  most reliable hierarchy; font size covers PDFs without them.
- **Model provider per use, behind one interface** (`llm/`): figures, short
  questions and translation have different needs (local and free vs. better
  translation), so each use picks its provider; the default keeps everything on
  Ollama, as before.
- **Claude Code CLI with a temporary PNG and the `Read` tool**, not images in a
  `stream-json` message: one plain `claude -p` call per question, in an empty
  temporary folder deleted after the call (no project `CLAUDE.md` in the
  prompt, no image left behind).
- **Docling describes figures only with Ollama**: Docling calls an
  OpenAI-compatible URL directly; with another images provider its description
  is off and the image reader does the work in `model` mode.
- **Boxes are only marked; moved only with a split sentence + the model's YES**:
  moving text wrongly taken as a box would scramble reading order silently.
- **Running header = same height on every page**, not "in the margin": in
  Deadlands/SWADE the header is rotated text on the side, and repeated content
  labels appear at varying heights.
- **The watermark is never repeated in the report**: it holds personal data.
- **PDF errata annotations are not handled**: they were added by the user to
  one book. Do not reopen.
- **Misaligned tables are only warned**: fixing them would mean inventing values.
- **Real text under a figure is never transcribed**: it comes from the PDF and is
  re-inserted where the gap is unambiguous; a model transcription replaces lost
  lines with invented ones.
- **Drawn page numbers**: only small figures whose only text is the page number
  are dropped; margin columns with art are kept (dropping them would lose art).
- **Chapter running footers are not removed**: Docling already drops them.
  Reopen only if they show up; the rule would be: the same line (or "capítulo +
  word") on 8+ pages, always at the edge (height ≤ 0.06 or ≥ 0.94), in page runs,
  removed only on those pages.
- **The report shows only review items by default**: automatic changes hid the
  `[REVIEW]` entries. Detail lines right after a review entry ending in ":" stay
  with it.
- **"PARTE N:" joined to the heading only with ":"** and only when nothing but
  blank lines separates them.
- **Warnings first, fixes later**: missing and out-of-order text are only warned
  until real cases show how to fix them safely. `warn_out_of_order` runs after
  `move_boxes` so it does not flag sentences already rejoined.
- **Image folder `<name>_files`** (Obsidian's convention), one per output file.
- **The PDF image is the source, Docling only places it**: Docling crops the
  rendered page (text, frames, cut figures); the embedded image is clean. The
  crop is the last resort, with its reason.
- **pypdfium2 for the images, not PyMuPDF**: PyMuPDF works as well but is
  AGPL/commercial; pypdfium2 is BSD/Apache and lists a whole book in under
  1 s. Its own image render resamples, so pixels are decoded as stored and the
  mask comes from pypdf.
- **Pre-triage with three answers, `auto` by default**: an extra image costs a
  click in the review, a lost one may never be noticed; `doubt` is kept and
  listed. The review folder is optional (`--image-review manual|doubt`); its
  decisions are stored by image id next to the output, outside git.
- **Image names by printed page** (`p047-01`): stable between conversions and
  traceable to the book; renaming is the vault's job.
- **Images format `webp` by default, `preserve` as an option**: WebP q92 with
  lossless alpha is small and fits most uses; `preserve` adds no new loss
  (original JPEG bytes, JPEG turned without decoding, else WebP lossless) at
  6–18× the size for masked JPEGs. WebP q92 over a JPEG is a second lossy
  generation, accepted for the default.
- **Labelled maps and montages: the render is linked**, the clean original or
  the pieces are saved unlinked (listed in the manifest).
- **Pages printed sideways stay as on the page** (not turned to read).
- **One glossary, as TSV, regenerated on every run**: easy to edit by hand;
  automatic rows are regenerated so a wrong pair from an old run does not stay
  forever; manual rows never change. Inclusive language has no rule of its own:
  it follows the glossary.
- **Match by content before order**: alphabetical lists differ by language; never
  match by elimination; composition is positive evidence only.
- **Translator: a failure stays in English**, with the attempt in the report: no
  wrong rule in Portuguese. Lines made only of terms and numbers skip the model.
  Model `gemma:gen`, chosen by the chrF evaluation against the official editions.
  The English prompt scores the same as the earlier Portuguese one (Deadlands
  p. 39–46: 80.1% × 80.0%; SWADE p. 97–104: 75.2% × 75.7%).
- **English in the code, Portuguese only where the book is**: messages, reports,
  file names and model prompts are in English; words matched against book text
  and what goes into the Markdown read in Obsidian (`📄 Pág. X`, image alt
  text) stay in Portuguese.

## Contributing

### Principles

- **Conservative**: failing to fix a case is acceptable; changing correct text
  is not. When in doubt, leave it and log `[REVIEW]`.
- **Measure before deciding**: every new rule is measured on real cases (open the
  image, compare good × bad cases) before it becomes a threshold.
- **No loose constants**: every threshold is a step parameter, with the measured
  value in the docstring and the rule in [Step rules](#step-rules).
- **Languages**: code, messages, reports, model prompts and this README in
  English; book text the rules match, and what goes into the Markdown, in
  Portuguese; `AGENTS.md` in Portuguese.

### Outside git

Copyrighted or personal: `sample_pdfs/` (test PDFs), `tests/reference/` and
`tests/golden/` (book text used by the regression tests), `tests/runs/` and
`book_outputs/` (conversions), `glossary/` (book pairs and glossary),
`.translation_cache/` (translation cache). A clean clone runs only the unit tests;
the regression tests are skipped without failing. Ask the maintainer for these
files if you are going to change text rules.

### Workflow for a change

1. Pick an item from the [Roadmap](#roadmap) (or propose a new one there).
2. Run the quick tests and `tests.test_regression_post` before changing anything.
3. For large or risky changes, describe the analysis and measurements and wait
   for approval before implementing.
4. New step: see [Step contract](#step-contract-steppy).
5. To iterate quickly on a real conversion, use the checkpoint.
6. When done: remove the item from the Roadmap, document the step in this README
   (step table and [Step rules](#step-rules)) and add a line to
   [Decisions](#decisions) if a choice was made.

## Roadmap

**Awaiting decision** (implemented, off by default):

- Enable `join_split_paragraphs.position_check` (join by column position when
  the text check fails). Changes the `post` golden files (SWADE).
- Enable `join_split_list_items.uppercase_continuation`. Changes the `post`
  golden files (Livro de Regras, Compêndio, Hell).

**Next:**

- **Images of the conversions made before the manifest** (`figure_NNN.png`,
  `book_outputs/2026-11-29/`, corrected by hand): match each file to a PDF image
  by the page marker before the link and visual similarity, rename it, relink,
  write the manifest; `[REVIEW]` what does not match; `--dry-run` first. Then
  `images extract` works on them.
- Label Players Introduction and Lago Crater with the review folder and
  re-measure the pre-triage on them (books not used to find the rules); check
  one book of another publisher (Tormenta 20, Numenera).
- Recover the real PDF text of a figure whose text is only a short number
  (Lago Crater section numbers "47" over a divider image) as a heading, and
  measure on the gamebook before turning it on.
- Drop a figure whose only embedded images are discarded as `repeated` (skull
  ornament, ink stains): measure on the six books that no kept drawing has this
  pattern first.
- Handouts (text over a paper image) told apart from box paper: today both are
  "text over opaque pixels"; a render of the area would keep them.
- Replace Docling's `&amp;` with `&` outside code (keep `&#124;` in table cells).
- Keep the compound-word hyphen at a line break ("bem-sucedido") when "x-y"
  appears in the PDF and "xy" never does.
- Do not remove a content line equal to the running footer when the previous
  block ends with an open sentence.
- Warn about an item or paragraph ending in a word that cannot close a sentence
  ("de", "por", "the") when the continuation does not follow.
- Join split sentences across an image or page marker (PDF confirms A→B; B starts
  in lowercase, "(" or a digit, or is short, ends with a full stop and has no
  "Name:").
- Wild Card icon read as "c" ("### c VIÚVA CHOROSA"): replace it in `post` only
  when the "c" comes from the symbol font; representation to be decided.
- Rebuild table continuations that come out as loose lines (name + N values +
  note), accepted only when "name+values" appears in sequence in the PDF text.
- Re-insert PDF text missing from the Markdown when the place is unambiguous;
  speech balloons as a quote below the page. Count real losses in the next full
  conversions first.

**Later:**

- Reorder text that flows around figures (by column, then y; same words).
- Rebuild grid-less and misaligned tables from PDF coordinates, starting from the
  pages flagged by `warn_unrecognized_tables`; never fill missing values.
- Detect boxes whose title is not the first item.
- Send ambiguous `[REVIEW]` cases with a short answer to the local model.
- One more fake-Docling case (Tormenta 20 or Numenera page) to cover
  `split_jumped_text` and `handle_figures`.

**Translation:**

- Empty answers from `gemma:gen` on the figure-triage and box-continuity prompts
  (12 of 40 box questions, 2 of 22 figures): try `reasoning_effort: "none"` there
  too, as in the translator.
- Proper names that contain a term ("Buffalo Bill", "Law & Order Party"): `keep`
  row per name, or skip the term check inside a longer capitalised name.
- Confirm "by position" glossary pairs with the model (exact pick of an existing
  PT heading only).
- Terms from running text, proposed by the model from paragraphs already
  matched by content (always `proposed`).
- Send a table as one JSON so a term stays the same inside it.
- Retry untranslated headings alone, flagged as headings.

**Model providers:**

- `anthropic_api` provider (Anthropic SDK): `temperature` and `max_tokens`
  honoured and no process start per call; billed on the API, not on the
  account.
- Generic OpenAI-compatible provider (LM Studio, vLLM...) from the Ollama
  client, with `check` optional.
- Parallel calls for providers that allow them (`claude_cli`, APIs), e.g. the
  translation batches.

**Small:**

- `profile` suggests `--set measure_fonts.threshold=...`.
- `config` validates steps and parameters, as `convert` does.

**Check in the next reconversion:** `[REVIEW] box moved`, `PDF text covered by
a figure, re-inserted into the paragraph`, `text of another column split` and
`PDF text missing from the Markdown` entries.

## License

[MIT](LICENSE). The books used in the tests are not part of the repository.
