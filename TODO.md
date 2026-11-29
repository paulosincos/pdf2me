# pdf2md — TODO

What is still open. Implemented behaviour is documented in `PDF2MD.md` (§5),
agent instructions are in `AGENTS.md`. Every new item becomes a step (or a step
parameter) of the package: see `PDF2MD.md` §3.2. When an item is done, remove it
from here and document it in `PDF2MD.md` §5 (plus a row in §4.4 for a new step
and an entry in §9 if it changed a golden output).

Project rules that apply to every item: be conservative (missing a case is
acceptable, changing correct text is not), measure on real books before turning
anything into a threshold, expose thresholds as step parameters, and wait for the
user's go-ahead ("implemente") before large or risky changes.

## Summary

| # | Item | Status |
|---|---|---|
| 1 | Decide whether to enable `join_split_paragraphs.position_check` | **implemented, off; user decision** |
| 2 | Decide whether to enable `join_split_list_items.uppercase_continuation` | **implemented, off; user decision** |
| 3 | `&amp;` from Docling in the text | small fix, proposed |
| 4 | Re-insert PDF text missing from the Markdown (the warning exists) | fidelity fix, after measuring |
| 5 | Rules suggested by the manual fixes of 2026-11-29 | candidates, to be measured |
| 6 | Table continuation as loose lines (vehicles, equipment) | improvement, proposed (cheap subcase of 8) |
| 7 | Reading order around figures, phase 2 (reorder) | improvement (hard) |
| 8 | Rebuild grid-less (and misaligned) tables from PDF coordinates | improvement (hard) |
| 9 | Recovered images at their exact position | improvement |
| 10 | Boxes that do not start with their title | limitation, no defined solution |
| 11 | Ambiguous cases decided by the model | idea |
| 12 | Test coverage: one more fake-Docling case | infrastructure, optional |
| 13 | Translation follow-ups (glossary review, model-checked pairs, running-text terms) | improvements, after the user reviews the Hell translation |
| — | Small items (`profile` threshold suggestion, `config` validation) | cleanup |
| — | Checks for the next reconversion | validation |

Items 7–11 were postponed by the user on 2026-11-28.

## 1. Enable the position check for paragraph joins

Implemented and **off by default** (`PDF2MD.md` §5.18).
`join_split_paragraphs.position_check`: when the text check fails, the join is
accepted if A is the last line of a column and B the first line of the next
column (same page or the next one), with the same font and size.

Measured: 4 reference books → 4 new joins, all correct; the 2 refusals that were
wrong joins stay refused. Full SWADE conversion → 7 joins, all correct.
"Pequenino" is still refused.

**Decision:** enable by default? It rewrites the `post` golden files (only SWADE
changes: 4 paragraphs joined).

## 2. Enable uppercase continuation for list items

Implemented and **off by default** (`PDF2MD.md` §5.21).
`join_split_list_items.uppercase_continuation`: A is "Name: text" without final
punctuation; B starts with an uppercase letter, is short (≤ 40 characters), has
no ":" and ends with a full stop; the PDF check must pass.

Measured on the 4 reference books: 13 joins, all correct ("Destemido: Imune a
Medo e ⟂ Intimidar.", "…por ⟂ Penumbra ou Escuridão."). In the current full
conversion of the Livro de Regras, 3 of the old cases already come whole from
Docling and 1 is still split.

**Decision:** enable by default? It rewrites the `post` golden files (Livro de
Regras 9, Compêndio 1, Hell 3 items joined).

## 3. `&amp;` from Docling in the text

Docling's export escapes `&` as `&amp;` (96 occurrences in the final conversions:
"Smith &amp; Robards", "The Quick &amp; The Dead"; also in `tests/reference/`).
Obsidian shows `&` in reading mode, but searching for "Smith & Robards" finds
nothing.

**Proposal:** a small `post` step that replaces `&amp;` with `&` outside code
blocks. Leave `&#124;` alone (pipe inside a table cell, 8 occurrences). Changes
the `post` golden files (Compêndio 13, Livro de Regras 17, Hell 39).

## 4. Re-insert PDF text missing from the Markdown

The warning exists (`warn_missing_text`, `PDF2MD.md` §5.24). The case that
motivated it (Numenera PDF 29) is now correct thanks to §5.15.

What is lost, by measurement:

- Old conversions of the 4 books: mostly character speech balloons (SWADE: Red,
  Gabe), credits/catalog record, one paragraph (Livro de Regras PDF 94, Domínio),
  character sheets and one box (Hell PDF 7 and 61).
- Full SWADE, `auto` mode (2026-11-29, `tests/runs/swade_auto/`): 7 warnings,
  all real losses — 5 speech balloons (PDF 139, 170, 181, 186, 193), credits
  (PDF 4) and one table row (PDF 99, "M5A1 Stuart": only the name survived).
- Final conversions of 2026-11-29 (`saida_livros/2026-11-29/`): Livro de Regras
  4, Compêndio 1, Hell 4, The Abominable 4 warnings. The Abominable PDF 105 lost
  a body sentence ("as strange as the Arnold Ice Cave. Unlike other caves in the
  Badlands,"): a good base case.

**Next step:** count the warnings in new full conversions. If real loss is
frequent, re-insert only when the place is unambiguous (as in §5.15: the end of A
and the start of B are adjacent in the Markdown and the missing piece sits between
them in the PDF); recover the rest below the page block with `[REVISAR]`.
Speech balloons float over the art and have no unambiguous place: recover them
as a quote below the page.

## 5. Rules suggested by the manual fixes of 2026-11-29

The final outputs in `saida_livros/2026-11-29/` were fixed by hand after the
conversion (`PDF2MD.md` §9). These problems should be caught by the converter;
none is implemented, all are candidate rules to be measured first.

- **Compound-word hyphen lost at a line break** ("bem-sucedido" → "bemsucedido",
  "ghost-rock" → "ghostrock"): 74 cases in 5 books. Idea: when joining "x-⏎y",
  keep the hyphen if "x-y" appears mid-line somewhere in the PDF and "xy" never
  does. Applied this way to the outputs: no false positive seen.
- **Content line equal to the running footer removed** (Compêndio PDF 114:
  "MARIO DEL FARRO: Use o Cidadão de" + "Deadlands: O Oeste Estranho." lost the
  2nd line, equal to the footer "DEADLANDS: O OESTE ESTRANHO"). Idea for
  `remove_repeated_lines`: do not remove the whole line when the previous block
  ends with an open sentence, or when the line has final punctuation and the
  footer does not.
- **Split sentence with short pieces gives no warning** (SWADE PDF 19,
  Pequeninos: "SORTE: … adicional por" + "sessão de jogo." and the item
  "TAMANHO -1" went after the images of the next ancestry). `warn_out_of_order`
  only looks at blocks of 40+ characters. Idea: warn about a list item or
  paragraph ending in a word that cannot close a sentence ("de", "por", "the"…)
  when the continuation does not follow.
- **Split sentences whose continuation comes right after, not joined**: 109 in
  the outputs. Part of them is item 2 (uppercase continuation, off); part crosses
  an image or a page marker. The manual criterion (PDF confirms A→B; B starts in
  lowercase, "(" or a digit, or is short, ends with a full stop and has no
  "Name:") got all 109 right; worth measuring as a rule.
- **Wild Card icon rendered as "c"** (Deadlands: ~260 occurrences, "### c VIÚVA
  CHOROSA", "cCYRUS"): the symbol font draws the icon with the letter "c".
  Decide the representation with the user (`saida_livros/2026-11-29/PENDENTES.md`
  §1) and replace it in `post`, only when the "c" comes from the symbol font
  (pypdf gives the font name).

## 6. Table continuation as loose lines

Found while reviewing the final conversions (2026-11-29). When a stat-block
table (name + 6 values + "Notas"/"Observações") continues on the next page, or
has the column labels interleaved, Docling puts each cell on its own line;
sometimes the name becomes a `######` heading.

Cases: SWADE PDF 98–99 (military vehicles, 11 rows); Livro de Regras PDF 38
(land and water vehicles, 9), PDF 44–45 (land, water and air, 12), PDF 40–41
(clothing, elixirs, devices: Item | Custo | Peso, 21). `warn_unrecognized_tables`
already flags all of them ("valores soltos", "cabeçalho de colunas fora de
tabela").

**Idea:** with a known column count (previous table or loose header), build the
row from the name + N following values + the note, and accept it **only if**
"name+values" (compacted, `−`/`–` → `-`) appears in sequence in the pypdf text of
the page; otherwise leave it alone. This is how the 2026-11-29 outputs were fixed
by hand: all 53 rows matched the PDF.

## 7. Reading order around figures (phase 2)

Phase 1 is done: the warning `[REVISAR] possível texto fora de ordem`
(`warn_out_of_order`, `PDF2MD.md` §5.25) catches "Pequenino" and sentences cut
by a box, heading or table (12 warnings in the full conversions, all true).

**Problem.** When text flows around an illustration, Docling orders the pieces by
height, not by column, and interleaves pieces of different columns.

**Base cases:**

- SWADE p. 17: "Pequenino" fills the whole first column; the text after the
  images belongs to it, and "metro de altura…" comes out shuffled (complete, but
  out of order). It shows up in the report as a refused join: "Medem cerca de
  um ⟂ em seu cenário".
- Livro de Regras p. 178: Pinças of the Bando de Filhotes de Carrapato. Not
  detectable from the order of the pypdf text: needs coordinates.

**Phase 2 (reorder):** reorder by column and then by y, only after measuring on
several cases, and checking that the reordered text has exactly the same words.

## 8. Rebuild grid-less tables from PDF coordinates

Today there is only the warning `[REVISAR] possível tabela não reconhecida`
(`PDF2MD.md` §5.19). Discussed with the user on 2026-11-28; postponed as the
heaviest and riskiest item.

**Problem.** Tables without grid lines, sometimes on a decorated background, are
read by Docling as loose text. Each cell becomes a line or a list item, and
numeric columns may land in the middle of another block.

**Base cases (use as tests):**

| Book | Printed page (PDF) | Table | Output |
|---|---|---|---|
| Deadlands Livro de Regras | 36 (38) | Veículos terrestres e aquáticos | header on one line ("Carroção Tamanho Manob. Vel. Máx. Resistência Trip. Custo"), values as items "- +1", "- 19 km/h" |
| Deadlands Livro de Regras | 38 (40) | Roupas; Elixires e Tônicos | loose "Item / Custo Peso"; some items became `######` |
| Deadlands Livro de Regras | 62 (64) | Favores | text and number column separated; "2", "3", "4" ended up inside the MNEMÔRIZADOR block |
| SWADE | (PDF 83, 99) | Armour; vehicles | column header outside a table, 61 loose values |

**Proposed approach:**

1. Start from the pages flagged by `warn_unrecognized_tables` (new step
   `rebuild_grid_tables`, right after it).
2. Get words with x/y from pypdf (`visitor_text`). Delimit the table region: from
   the column header (line with `COLUMN_WORDS`) to the next line that does not
   align with the columns (or a heading).
3. Find the columns from recurring start x positions (cluster with ~3 pt
   tolerance) and the rows from y. Full-width "Observações: …" lines become their
   own row (or a merged cell) below the item.
4. Build the Markdown table and **replace** the matching span in the Markdown
   (from the loose header to the last loose value).
5. Mandatory check before replacing: every number/value of the PDF region appears
   in the table, and all text removed from the Markdown is in the table. If not,
   only warn (as today).
6. Every rebuilt table goes to the report as `[REVISAR]`.

**Risks:** cells whose text wraps onto two lines (vehicle name), two-line headers
("Vel. Máx." / "(Km/H)"), side-by-side tables in two page columns, Favores (long
text on the left, number on the right).

**Cheap alternative:** crop the table region as an image and keep it next to the
text for manual checking.

**Tables misaligned by Docling (same path).** `warn_misaligned_tables` only
warns. Examples: Numenera's Lista de Cifras (PDF 275–276: numbers 1–20 missing,
"49 50" in one cell), Livro de Regras index (PDF 5: merged entries). Never fill
missing values by inference.

## 9. Recovered images at their exact position

Images that Docling missed and that are recovered from the PDF go to the end of
the page block. The vertical position of the image (pypdf) and of the text items
(Docling `prov.bbox`) would allow inserting them between the right paragraphs.

## 10. Boxes that do not start with their title

The conservative rule requires the first item of the group to be the box title.
Boxes whose title is read after the first paragraph, or that have no title, are
not detected (e.g. "Criando Outras Perícias", Savage Worlds PDF 38). Possible
path: accept the title in any position if the rest of the group is contiguous and
inside the same background image; measure false positives on Tormenta 20 (Elfo
page, PDF 28) before adopting it.

## 11. Ambiguous cases decided by the model

Instead of a new rule for each ambiguous case, send to the local model only the
items the script already marks as `[REVISAR]` and that have a short answer (e.g.
"is this text a section heading or a table name?", "is this image content or a
decorative background?"). Keep the conservative decision when the answer is
doubtful and log it in the report. Cost: time (Ollama with parallelism 1); limit
the number of queries.

## 12. Test coverage: one more fake-Docling case

Coverage is 84% (`PDF2MD.md` §7). The weakest file that matters is
`steps/process/split_jumped_text.py` (29%): its cases (Tormenta 20 PDF 25,
Numenera PDF 24) are not in the 3 books of the fake Docling. A fake-Docling case
with a Tormenta 20 or Numenera page would cover it and `handle_figures`. The rest
is low risk.

Structural gaps to keep in mind: the golden files detect change, not error (they
are the prototype's outputs); without the files outside git, a clean clone only
runs the unit tests.

## 13. Translation follow-ups

The glossary extractor and the translator are done (`PDF2MD.md` §5.26–5.27).
Open points, by expected value:

- **User review of the glossary.** Several core skills come out right but as
  `proposed` (Fighting = Lutar, Notice = Perceber, Shooting = Atirar, Persuasion
  = Persuadir, Common Knowledge = Conhecimento Geral): too few votes. Marking
  them `reviewed` makes the translator enforce them. The 5 `divergent` rows and
  the `[REVISAR]` lines of `glossary/glossario.relatorio.txt` need a decision.
- **Model-checked pairs.** Pairs "by position" (`proposed`, ~88% right in the
  Deadlands sample) could be confirmed by the model: give it the EN heading with
  its first sentence and the PT candidates of the gap, accept only an exact pick
  of an existing PT heading. Measure on the hand-checked sample first.
- **Terms in running text** (plan §1.2.6): the model proposes pairs from
  paragraphs already aligned by content (always `proposed`). Would catch terms
  that are never headings nor stat items (Benny, Shaken, Wild Card...).
- **Tables as a whole** (plan §2.1): today the cells of a table go in the
  section batches like any segment; sending the table as one JSON would keep the
  same term the same inside it. Measure on the Hell tables first.
- **Proper names that contain a term** ("Buffalo Bill", "Law & Order Party",
  "Forest Fire"): the check requires the term's translation, so the segment
  stays in English (about half of the 39 refusals in Hell). Idea: a `keep`
  row per name, or skip the check when the term is part of a longer
  capitalised name. Also: the agreement slips seen in Hell ("aqueles bando").
- **Headings left untranslated by the model** ("Area Effect Attacks", "Firing
  Into Melee" in a SWADE test): they stay in English with `[REVISAR]`. A retry
  with the heading alone and an explicit "this is a heading" might fix them.

## Small items

- The `profile` command does not suggest `--set measure_fonts.threshold=...`
  automatically.
- The `config` command prints the final config but does not validate steps and
  parameters (only `convert` does, when the pipeline is built). Validating there
  would catch typos before a long conversion.

## Checks for the next reconversion

- **Boxes moved by the model** (§5.12): the 2 cases of 2026-11-28 and the full
  SWADE one (2026-11-29, box "A Hora de Ouro") were right. Check more
  `[REVISAR] quadro movido` entries in full conversions.
- **Fixes of 2026-11-28** (§5.15, §5.23) were measured only with `--images ocr`
  on the 12 excerpts. In the next run with the model (`tests.excerpts`) and in
  full conversions, check the `[REVISAR] texto do PDF coberto por figura,
  reinserido no parágrafo` and `texto de outra coluna separado` entries (none
  wrong in the excerpts), and whether a figure with real text stopped being
  transcribed when it should (e.g. a sign or poster with PDF text over it).
- **Missing-text warning** (§5.24): in the next full conversions, count the
  `[REVISAR] texto do PDF ausente do Markdown`, open a sample in the PDF and note
  real loss × index/table/credits. This measurement decides item 4.
- **Reconverting undoes the manual fixes** of `saida_livros/2026-11-29/`
  (`PDF2MD.md` §9): compare before replacing those outputs.
