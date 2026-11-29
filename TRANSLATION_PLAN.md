# Plan: Markdown translation with an official glossary

Status: **implemented on 2026-11-29** (discussed on 2026-11-28). What was
built, the measurements and the decisions are in `PDF2MD.md` §5.26 (glossary)
and §5.27 (translator); open points in `TODO.md` item 13. This file keeps the
original plan. Decisions taken on 2026-11-29 that change it:

- **One glossary** (`glossary/glossario.tsv`), not one per system or setting,
  easy to edit by hand; the do-not-translate list is the status `keep`, and a
  wrong automatic pair is blocked with `rejected`. Automatic rows are
  regenerated on every run; manual rows are never touched.
- **Inclusive language** (§2.4, §5): no rule of its own; the translator follows
  the glossary.
- **Alignment** (§1.2): headings are matched by content in any order first (not
  by sequence), and the stat blocks are a source of terms by votes (the core
  vocabulary is not in headings). Pairs: SWADE, Deadlands core and Companion.
- **Translator**: segments made only of glossary terms and numbers are
  translated without the model; a segment that still fails the checks after
  the retry stays in English (attempt in the report); the side-by-side file is
  optional; the first full book translated is Hell on the High Plains.
- **Model**: `gemma:gen`, chosen by the evaluation of §3 (it needs
  `reasoning_effort: "none"`).

**Goal.** Take a Markdown file already extracted by the `pdf2md` package and
produce a translated copy, e.g. from English to Portuguese. The translation is
done by the local Ollama model (`gemma:gen`) and uses a glossary with the
official translations of the game terms, extracted from books that exist in both
languages.

There are two pieces, built in this order:

1. `extract_glossary`: builds the static glossary from pairs of books.
2. `translate_md`: translates the Markdown block by block, using the glossary.

## 0. Origin of the idea and decisions (summary of the discussion)

**The user's original idea:**

- translate with the local `gemma`, sending block by block: paragraph by
  paragraph, heading by heading and term by term in tables;
- statically build a glossary with the official translations from books that
  exist in both languages, and send it along to the model.

**Recommended and accepted adjustments:**

| Decision | Reason |
|---|---|
| Each block carries the section heading and the previous translated block, as read-only context (§2.1) | Without context the model loses the gender of "it/they", terms defined earlier and the tone of the section |
| A table is sent whole, as JSON, not term by term (§2.1) | Guarantees the same translation for the same term within the table; numbers and dice never go to the model |
| The Markdown is protected with placeholders (§2.2) | Breaking the formatting is the most common defect of small models |
| Only the part of the glossary that occurs in the block is sent (§2.3) | A whole glossary, thousands of lines long, degrades a 12B model |
| The translation is checked automatically and produces a `[REVISAR]` report (§2.5) | Same principle as the converter: nothing changes silently; the "anti-summary" check is the same one used in the vault skills |
| The parallel books are also the test set (§3) | Lets us choose model and prompt by numbers, not by impression |
| Alignment between the books tolerates differences (§1.1–1.2) | The user's remark: they are editions from different publishers and countries, similar but not identical |
| Per-block cache (§2.6) | An interrupted run resumes where it stopped, and a glossary change only redoes the affected blocks |

---

## 1. Glossary extractor (`extract_glossary`)

### 1.1 Key premise: the books are not the same edition

The books in each language come from different publishers and countries, e.g.
Pinnacle (USA) and RetroPunk (Brazil). The content tends to be the same, but
there are differences:

- extra or missing sections, boxes, examples or illustrations;
- slightly different order;
- different pagination, with the offset drifting along the book;
- revisions or errata applied to only one edition, such as "$500" vs.
  "100 moedas";
- reorganised chapters or tables.

So **never align by page alone or by position alone**. Alignment must tolerate
insertions, deletions and swaps, and every pair needs a confidence score.

### 1.2 Alignment strategy (robust to differences)

1. **Anchors.** First find the language-independent common points:
   - numbers and dice (`d6`, `+2`, `2d6`, `Parry 5` / `Aparar 5`);
   - proper names, such as cities and characters;
   - table values, such as prices, weights and damage.

   Spans between two reliable anchors can be compared with each other.
2. **Heading sequences** (PDF bookmarks and Markdown headings): align the two
   lists with a sequence alignment that allows gaps (Needleman-Wunsch or
   `difflib.SequenceMatcher`). To score whether two headings match, use:
   - relative position in the book, tolerating page drift;
   - heading level;
   - anchors shared by the text right below;
   - section length.

   A heading without a match is recorded as "no counterpart", never forced into
   a pair.
3. **Closed lists** (Edges, Hindrances, Powers, Skills): align within the same
   chapter. Helpful signals:
   - shared requirement (`Novice` / `Novato`, `Agility d8+`);
   - Power Point cost;
   - alphabetical order, which changes with the language, so only as support.
4. **Index**: support only, never the sole source, because pagination differs.
5. **Tables and stat blocks**: align cell by cell only when structure and
   numeric values match.
6. **Terms inside running text**: the model proposes pairs from paragraphs
   already aligned. These pairs always enter as `proposed`.

### 1.3 Glossary format (`glossary/<system>.tsv`)

| column | content |
|---|---|
| `en` | original term, e.g. `Edge` |
| `pt` | official translation, e.g. `Vantagem` |
| `variants` | plurals and inflections: `Edges` -> `Vantagens` |
| `class` | edge, hindrance, power, skill, heading, rule, name… |
| `gender` | f/m, for agreement |
| `status` | `official` (high-confidence alignment), `reviewed` (approved by the user), `proposed` (needs review), `divergent` (the editions differ) |
| `confidence` | 0–1 |
| `source` | EN book and page, PT book and page |

- **Do-not-translate list:** thematic terms ("hombre", "hombres", "diñero",
  "caballero"), proper names and product names ("Deadlands", "Savage Worlds").
- **Same term with different translations** in different parts of the book: the
  term is marked `divergent`, all options are recorded and nobody picks one
  automatically.
- **Report** (`.relatorio.txt`, like the converter's): low-confidence pairs,
  headings without a counterpart and divergences, for review.

### 1.4 Reuse from the `pdf2md` package

- `pdf/bookmarks.read_bookmarks`, `text.similar`, `text.normalize` and
  `text.compact`.
- `pdf/offset.estimate_offset`, applied here as local drift rather than as a
  global value.
- The translation fits inside the package itself: the `markdown` engine plus new
  `post` steps (Markdown protection, per-block translation, checks), with
  parameters in the config; the `vision/ollama.py` client already exists.
- The books' Markdown already converted in `saida_livros/`.

---

## 2. Translator (`translate_md`)

### 2.1 Blocks

- **Translation unit:** one paragraph, or several short paragraphs together, up
  to about 300 words.
- **Read-only context:** the block goes with the section heading and the previous
  block already translated. The model translates **only** the marked span.
- **Headings:** sent to the model in batches, together with the glossary.
- **Tables:** the whole table at once, as JSON (list of cells), so terms come out
  the same. Cells with only numbers or dice are not sent.
- **Callouts (boxes):** title and body are separate blocks, and the `> [!note]`
  markup is preserved.

### 2.2 Markdown protection

The model receives text only. Before sending, whatever must not change is
replaced by placeholders (`⟦1⟧`, `⟦2⟧`…):

- page markers (`` `📄 Pág. N` ``);
- images, links and wikilinks;
- `**`, `*` and `` ` ``;
- tags and box markup.

When the file is assembled, the placeholders are put back. If one is missing or
duplicated, the block is translated again; if it fails again, it goes to the
report as `[REVISAR]`.

### 2.3 Per-block glossary

- Look up the glossary terms in the block, considering plurals, variants and
  capitalisation.
- Send the model **only the terms found**, because the whole glossary confuses a
  12B model. `official`, `reviewed` and do-not-translate terms are included;
  `proposed` terms only with a command-line option.

### 2.4 Prompt and model

- Temperature 0, prompt in Portuguese.
- Style rules:
  - write in Brazilian Portuguese, addressing the reader as "você";
  - keep the capitalisation of game terms as in the original;
  - do not summarise and do not add anything;
  - keep the do-not-translate terms;
  - optionally, follow the inclusive language of the RetroPunk editions
    ("personagem", "quem mestra", "Mestre" for everyone).
- Use the package's Ollama client (`vision/ollama.py`, with retries); model
  configurable with `--model`.

### 2.5 Automatic checks (per block)

1. Did every glossary term present in the original come out with its official
   translation? If not, retry once; if still wrong, `[REVISAR]`.
2. Numbers, dice and modifiers are identical in both versions.
3. No English left, checked with common words such as "the", "of", "and" and
   "with".
4. Translation length between 0.9 and 1.4 times the original, to catch summaries
   and omissions (the "anti-summary" check).
5. All placeholders are present (§2.2).

### 2.6 Practicalities

- **Per-block cache**, stored in `.cache_traducao/` and keyed by the hash of the
  text, the glossary and the model. An interrupted run resumes where it stopped,
  and a glossary change only redoes the affected blocks.
- **Output:** `<name>.pt.md` and `<name>.pt.relatorio.txt`, plus optionally
  `<name>.lado-a-lado.md` (side by side) for review.
- **Planned options:**
  - `--from en --to pt`;
  - `--glossary file.tsv`;
  - `--model`;
  - `--pages` (only the span between those page markers);
  - `--include-proposed`;
  - `--no-cache`.

---

## 3. Evaluation (before trusting the translation)

The parallel books are also a **test set**:

- Translate a chapter of the EN book and compare it with the same chapter of the
  official PT book.
- Metrics:
  - glossary accuracy (% of terms with the official translation);
  - chrF or similarity to the official text (`difflib`, no new dependencies);
  - number of `[REVISAR]` entries.
- Since the editions differ (§1.1), compare only high-confidence aligned spans.
- Use the evaluation to compare `gemma:gen`, `qwen:gen` and other models, and
  prompt variations.

## 4. Execution order

1. Prerequisite: the EN books as PDF or already converted to Markdown by
   `pdf2md`.
2. `extract_glossary`:
   1. headings and bookmarks;
   2. closed lists;
   3. tables;
   4. terms in running text (proposed).

   The user reviews the TSV.
3. `translate_md`:
   1. blocks and Markdown protection;
   2. per-block glossary;
   3. checks;
   4. cache.
4. Evaluation on one chapter (§3) and model/prompt tuning.
5. Document it in `PDF2MD.md` (or a guide of its own) and add tests in `tests/`.

## 5. Open questions (answered on 2026-11-29)

- Which EN/PT book pairs are available? SWADE, Deadlands core and Companion
  (the Companion differs from the Compêndio; the SWADE editions may be of
  different revisions).
- Should the glossary be per system, per setting or layered? **One glossary.**
- Should RetroPunk's inclusive language always be followed? **No rule: follow
  the glossary.**
