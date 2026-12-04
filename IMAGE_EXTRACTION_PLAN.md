# Image extraction plan

Plan to replace page crops by the images embedded in the PDF, stop losing
illustrations silently and let the user review the selection. **Nothing here is
implemented.** Measurements are the baseline to beat; when the plan is done, move
the resulting rules to `README.md` ("Step rules", "Decisions") and delete this file.

Labels: **[measured]**, **[read in code]** (not measured), **[proposal]**.

## Goal

1. Every real illustration of the book reaches the output, whole and clean.
2. No page text, frame or parchment around it, unless it belongs to the figure
   (labelled map, handout, montage).
3. Nothing is dropped silently: rejected images can be reviewed.
4. The image lands where it is in the book, not at the end of the page.
5. The user can review the selection **or** accept it automatically.

## Why the output has so many crops

The crop is the starting point; the original is only a fallback. [read in code]

1. Docling finds the figures on the rendered page and **crops the page**
   (`images_scale` 2). Surrounding text, frame and cut figures come from here.
2. `handle_figures.match_embedded` swaps the crop for the original only with the
   same page, aspect ratio within 12% **and** similarity ≥ 0.45. If one fails,
   the crop stays:
   - the aspect ratio depends on the crop: the worse the crop, the less likely
     the swap (a cowboy cut at the head never matches);
   - similarity compares a transparent original over white with a crop over
     parchment and text;
   - **position is not used**, though it is the best evidence available;
   - mirrored or rotated images are not handled: `page.images` gives the stored
     pixels, not the way the page draws them.
3. `read_embedded_images` may already have dropped the original, so there is
   nothing to swap, and nothing to recover if Docling also missed it.

## Measurements

Reference set: every embedded image of six books, triaged by hand by the user.
841 distinct images: **450 kept, 391 discarded**. Extracted with PyMuPDF (soft
mask applied, orientation as drawn). Only images with an xref were labelled.

### Swap in the real conversions [measured, `*.console.txt`]

| Book | Figures saved from Docling | Swapped for the original | Still a crop | Recovered |
|---|---|---|---|---|
| Compêndio | 41 | 19 (46%) | 22 | 4 |
| Hell on the High Plains | 58 | 25 (43%) | 33 | 2 |
| Livro de Regras | 91 | 56 (62%) | 35 | 20 |
| Abominable Northwest | 67 | 18 (27%) | 49 | 1 |
| Savage Worlds | 84 | 40 (48%) | 44 | 15 |
| **Total** | **341** | **158 (46%)** | **183 (54%)** | **42** |

Some crops are right (several layers, text over the image); how many is not
measured.

### `read_embedded_images` × triage [measured]

Matched by page and pixel size. Extra = returned by the step, deleted by the user.

| Book | Kept by the user | Found by the step | Extra |
|---|---|---|---|
| Compêndio | 34 | 31 (91%) | 4 |
| Abominable Northwest | 81 | 44 (54%) | 3 |
| Hell on the High Plains | 74 | 48 (64%) | 5 |
| Livro de Regras | 95 | 90 (94%) | 6 |
| Savage Worlds | 103 | 83 (80%) | 3 |
| Horror at Headstone Hill | 63 | 50 (79%) | 1 |
| **Total** | **450** | **346 (77%)** | **22** |

Precision is already good (346 of 368, 94%); **recall is the problem**. The 104
losses:

| Cause | Images | Examples (book page) |
|---|---|---|
| Text over it, covered, repeated or texture rules | 62 | Northwest 10, 12, 27, 41; Hell 24, 35, 73 |
| Page aspect ratio and width > 1000 px | 25 | Northwest 6, 74, 140 (state maps), 28, 56 (cut-out figures); Horror 18 |
| Shortest side < 120 px | 17 | mostly publisher logos: low value |

Losses were attributed to the first rule that applies, so an image may break more
than one. "Page aspect ratio" drops full-page art **even with no text on the
page**, and also cut-out figures whose file happens to have page proportions.

### The text rule [measured]

Text in the central area of the image box (`text_in_core` ≥ 100), main images only:

| | Kept | Discarded |
|---|---|---|
| Text ≥ 100 | 63 | 54 |
| ... of which > 15% of pixels transparent | **59** | not measured |

The rule treats **text flowing around a cut-out figure** as text on top of it:
the bounding box includes the transparent area. Northwest 12 (moose): 226
characters, 66% transparent. The four opaque kept images include labelled maps
(Northwest 47, 126, 195).

### Other facts [measured]

- In the five books other than Horror, about 4,200 image objects are drawn;
  most are frames and masks. The single-channel inline images checked were
  masks and shadows, not art.
- `pypdfium2` 5.15.2 (BSD-3/Apache-2.0) is in the venv but **no package
  requires it**: it must be added to the project dependencies. It lists the
  image objects of a whole book, forms included, in under 1 s (both new books
  together: 0.6 s), with the placement matrix. Mirrored images have a negative
  matrix term: Northwest PDF p. 4 (beaver), PDF p. 14 (moose).
- `get_bitmap(render=True)` applies mask and matrix but **resamples**
  (Players Introduction: 4109×2752 → 4109×3118, 319×239 → 320×240) and adds
  alpha on the edges: not usable for the output. `render=False` gives the
  native pixels **without** the soft mask.
- pdfium gives no object number; `get_data(decode_simple=False)` gives the raw
  stream bytes, the same pypdf reads: their hash joins both libraries.
- Images ≥ 120 px by filter and mask (pypdf):

  | Book | JPEG, no mask | JPEG + SMask | Flate (+ SMask) |
  |---|---|---|---|
  | Players Introduction | 10 | 6 | 1 |
  | Lago Crater | 22 | 20 | 2 |
  | Abominable Northwest | 31 | 65 | 6 |

  All with an `ICCBased` colour space.
- Size by kind of image (distinct, ≥ 120 px; PDF = stream + mask stream):

  | Book | Kind | Images | PDF | WebP lossless | WebP q95 + lossless alpha |
  |---|---|---|---|---|---|
  | Players Introduction | JPEG copied | 5 | 0.24 MB | 0.24 MB | – |
  | | JPEG + mask | 2 | 0.44 MB | 8.04 MB | 1.45 MB |
  | | JPEG mirrored | 3 | 0.29 MB | 4.93 MB | 0.98 MB |
  | | JPEG + mask, mirrored | 3 | 0.33 MB | 2.65 MB | 0.86 MB |
  | | Flate + mask | 1 | 0.12 MB | 0.07 MB | 0.06 MB |
  | | **Total** | 14 | **1.42 MB** | **15.92 MB** | |
  | Lago Crater | **Total** | 44 | **1.47 MB** | **5.52 MB** | |

  Lossless stores the JPEG noise exactly, which compresses badly: 6–18× the
  JPEG. PNG is about 1.5× WebP lossless.
- The pypdf measurement over six books took more than 10 minutes.

### New books [measured]

Not labelled yet; labelled with the review folder (step 4 of the order of work).

| Book | Pages | Image objects | ≥ 120 px | Mirrored/rotated | Forms | Role |
|---|---|---|---|---|---|---|
| HHH Players Introduction | 8 | 50 | 39 | 22 | 60 | end-to-end test, golden |
| Crônicas do Lago Crater | 110 | 848 | 220 | 64 | 529 | validation only (no tuning) |

## Cases to support

| Case | Example | Wanted |
|---|---|---|
| Cut-out figure, text around | Northwest 12 | original with transparency |
| Mirrored / rotated | Northwest 2; Horror 8 (map), 126 (telegram) | as drawn; pages printed sideways stay as on the page + `[REVIEW]` |
| Full-page art | Livro de Regras 160 | original |
| Full-page map | Northwest 6, 74, 140 | original |
| Map, labels are PDF text | Northwest 47, 66; Compêndio 109 | labelled render linked; clean original saved, unlinked |
| Map, labels in the image | Hell 37, 62, 65 | original only |
| Handout: text over paper | Horror 123, 126 | render of the area |
| Montage of several images | Northwest 5, Hell 5 (cards) | render linked; pieces saved, unlinked |
| Spread or cover in one image | SWADE PDF 1–2; Northwest PDF 1 | render each page |
| Same art on several pages | Livro de Regras 178 (ticks) | one file, several links |
| Box paper, frames, stains, stars | all | rejected (reviewable) |
| Art stored but never drawn | Northwest xref 5150 (yeti) | review only: no page |
| Vector art | none found | render of the area |

## Proposal

Invert the order: **the PDF image is the source; Docling says where it goes.**

### 1. Inventory — `collect_images` [proposal]

One record per distinct image: pages, box, orientation, pixel size, transparency,
share of the page, uses, contrast, uniformity, text over **visible** pixels,
coverage by later images, and a stable id/hash. Reads forms recursively.

- Library: `pypdfium2` (decided; PyMuPDF is AGPL and not installed) for the
  list, the boxes and the matrix. Stable id = hash of the raw stream bytes.
- Pixels at native size, never resampled: `render=False` (pdfium converts the
  colour space), plus the alpha decoded from the image's `/SMask` (pypdf, found
  by the same raw-stream hash; a mask of another size is resized, never the
  image). To verify on CMYK and Indexed images.
- Orientation from the matrix: mirror and 90° turns by exact transposition. A
  non-proportional stretch (Players Introduction 4109×2752 drawn as 3118 high)
  keeps the native pixels; other angles → `doubt`.
- Image decoding errors go to the report, not only to the console.

### 2. Pre-triage [proposal]

Three answers with the reason, instead of keep/drop: `keep`, `discard`, `doubt`.

| Today | Change |
|---|---|
| Page aspect and width > 1000 → drop | drop only if it covers the page **and** (repeats or has running text on it) |
| Text in the box ≥ 100 → drop | count text over **opaque** pixels only; transparent figure → keep |
| Opaque with text over it | short, sparse labels → map (`keep` + render); paragraphs → box paper (`discard`) |
| < 120 px, > 4:1, low contrast | `doubt` unless repeated |
| Repeated on 3+ pages | `discard` only for backgrounds/bands; else `doubt` |
| Covered by a later image | `doubt` if it is the base of a montage |

Logos are a separate, switchable class (`discard` by default). Every threshold
is a step parameter, measured on the reference set. Precision may fall: an extra
image costs one click in review, a lost one may never be noticed.

### 3. Review, optional [proposal]

The pre-triage proposes; the user may operate on it.

| Mode (`--image-review`) | Behaviour |
|---|---|
| `auto` (default, decided) | accepts the pre-triage; `doubt` is kept and listed as `[REVIEW]` |
| `manual` | writes the review folder and stops; a second command applies it |
| `doubt` | like `manual`, only for the `doubt` items; the rest is accepted |

Commands: `pdf2md images review book.pdf out.md` writes the review folder
(`<name>_review/` next to the output) from the inventory and the pre-triage
only, without Docling, in seconds; the next conversion, or `pdf2md images`,
applies it. `--image-review manual` on a conversion is the same as running
`images review` first and stopping.

The manual flow below was used on the six books and worked well:

1. One folder per book, with `keep/`, `doubt/` and `discard/`. File name =
   book code + printed page + sequence (`AN p055-01`); previews visible in the
   file explorer.
2. The user deletes junk, or moves a file between folders. **Files are never
   renamed**: the name is the key.
3. The manifest (CSV: page, box, hash, reason, measures) stays in the folder.
4. The command reads the folder again: what is there is kept. The decision is
   stored in a **decisions file next to the output, keyed by image hash**, so a
   reconversion reuses it and asks only about new images.
5. Optional notes per image (caption, "keep both versions", "montage", "split").

Rules:

- `auto` and `manual` must give the same result when the user changes nothing.
- Rejected images stay in the review folder until the user clears it.
- Never delete or overwrite a folder the user already worked on: stop and tell.
- A contact sheet (numbered thumbnails) helps review in bulk.
- The decisions are also labelled data: use them to re-measure the thresholds.

### 4. Place in the text [proposal]

1. Match image × Docling figure **by overlap of the boxes** on the page
   (orientation and cropped edges no longer matter). Aspect and similarity only
   break ties.
2. Docling figure with an image: use the original, at Docling's position.
3. Image with no Docling figure: insert after the nearest text item in the same
   column (image box × `prov.bbox`), not at the end of the page. This covers the
   Roadmap item on the exact position. Ambiguous: end of page + `[REVIEW]`.
4. Docling figure with no image: keep the crop (today's behaviour) + `[REVIEW]`.
5. Text over the image (labels, handout), montage or vector: render the area at
   a higher scale (2.5–4 was used here), without annotations, plus the clean
   original when there is one.
6. Crop only as a last resort; the report says why.

Title banners, transcriptions, real text under figures and box marks keep their
current rules. Check `detect_title_banners`, `mark_boxes` and `split_jumped_text`:
they share the figure list or the embedded images.

### 5. Files and links [proposal]

- Name by page (`p047-01.webp`, `p047-01_labels.webp`) instead of `figure_NNN`:
  stable between conversions and traceable to the book.
- Format strategy, a parameter (`image_format`), with an override per image
  in the decisions file (decided):

  | `image_format` | Rule |
  |---|---|
  | `webp` (default) | everything WebP lossy, `webp_quality` 92, alpha lossless; one extension |
  | `preserve` | fixed table by image kind, below |

  `preserve`, chosen from the stream filter, the mask and the matrix:

  | Image in the PDF | Output |
  |---|---|
  | JPEG, no mask, drawn as stored | original bytes, `.jpg` |
  | JPEG, no mask, mirrored or turned 90° | block transform without decoding (as `jpegtran`), `.jpg`; WebP lossless if the transform is not exact or the library is missing |
  | JPEG + mask; Flate; others | WebP lossless |
  | Renders, crops | WebP lossless |

  - Library for the block transform: `jpeglib` (MPL-2.0; Windows wheel with
    libjpeg inside, reads and writes the DCT coefficients). PyTurboJPEG was
    left out: it needs the libjpeg-turbo DLL installed apart. The transform is
    exact only when the sides are multiples of the JPEG block.
  - Cost of `preserve`: Players Introduction 15.9 MB against 1.4 MB in the PDF
    (13 MB from five large images); Lago Crater 5.5 MB against 1.5 MB. `webp`
    with q95: 3–4× smaller than lossless.
- The same image always gives the same file; the report says which rule was used.
- One file per distinct image, linked as many times as it appears.
- **Manifest** next to the output, written by the conversion: per image the
  name, id (raw-stream hash), page, box, origin (original, render or crop, with
  Docling's box so a crop is redone without Docling), format used.
- Report per page: kept, discarded and doubt, with reasons; a final table with
  originals, renders and crops.

### 6. Images only command [proposal]

Re-extracts images of a conversion made by this version, without reconverting
the text:

```text
pdf2md images book.pdf out.md                  # everything
pdf2md images book.pdf out.md --only p047-01   # one or more images
pdf2md images ... --image-format preserve --webp-quality 95
```

1. Reads the manifest, re-encodes only what was asked, replaces the file.
2. If the extension changes (`.webp` → `.jpg`), rewrites **only the link** in
   the `.md`; checks that the rest is byte-identical, keeps a `.bak`.
3. A choice made for one image goes to the decisions file, so a full
   reconversion keeps it.
4. `--dry-run` lists what would change.

Conversions with no manifest (`figure_NNN`, `book_outputs/2026-11-29/`) are not
handled: their migration is a later item (Roadmap).

## Order of work

1. Copy the labels (see below) to `tests/reference/images/`, box converted to
   origin bottom left, and write the measurement tool: recall, precision and
   losses per rule, per book. Labels join by book, PDF page, pixel size and box
   (the `sha` column was computed on PyMuPDF pixels and does not match).
   Add `pypdfium2` to the dependencies.
2. `collect_images`, with unit tests on small synthetic PDFs (mirror, rotation,
   soft mask, form, repeated image). It takes the place of
   `read_embedded_images` in `default.json`; no legacy mode.
3. Pre-triage, tuned on four of the six books and checked on the two left out.
4. Review folder and decisions file (modes `auto`, `manual`, `doubt`). Used at
   once to label Players Introduction and Lago Crater.
5. Match by overlap (replaces `match_embedded`) and placement; compare with the
   crops, page by page. Docling keeps `images_scale` 2: the crop still decides
   transcription × drawing and is the fallback.
6. Format strategies (`webp`, `preserve`) and manifest.
7. Images only command.
8. Renders (labels, handouts, montages).
9. Update golden files (Players Introduction becomes one), README and Roadmap;
   delete this file.

Each step is usable on its own. Steps 1–3 recover the most images at least risk.
The text of the Markdown must not change: only image links may differ. This is
a test: output with image links normalised = golden.

Out of scope, goes to the Roadmap: migrating the conversions with no manifest
(`figure_NNN`, corrected by hand) to the images only command: match each file
to a PDF image by page marker and similarity, rename, relink, `[REVIEW]` the
rest, `--dry-run` first.

### Targets

| | Now | Target |
|---|---|---|
| Recall on the triage, logos excluded | 77% (logos included) | ≥ 98% |
| Lost without being listed for review | 104 | 0 |
| Figures still saved as a crop | 54% | only cases with no original, each with a reason |
| Precision of `keep` | 94% | ≥ 90% |

Recall counts an image kept by the user as found when it ends `keep` or
`doubt` (both reach the output or the review); precision counts `keep` only.

The same six books were used to find the rules. Before trusting the numbers,
check at least one book of another publisher (Tormenta 20, Numenera).

## Data for the next session

Outside the repository (copyrighted); the folder is the user's, do not delete it:
`C:\Users\paulo\Deadlands - Triagem de Imagens\`

- `_rotulos.csv`: one line per image (book, file, printed page, xref, uses, size,
  box, hash, `mantida` 1/0). Box in points, **origin at the top left**; pypdf uses
  bottom left. Page printed = PDF page − 2 in all six books.
- `_manifesto.csv`, `_manifesto HHH.csv`: the same data before the triage.
- `<BOOK>/`: what the user kept. Files numbered `-9x` and with words in the name
  are renders made later, and `-xNN` are images without an xref: not labelled.
- `_scripts/`: the scripts used (extraction, contact sheets, review note,
  measurements). Paths are hard-coded; reference only.

Codes: SW Savage Worlds (`Savage Worlds - Edição Aventura (Revisada)`, 250
pages), DL Livro de Regras, CP Compêndio, IPA Hell on the High Plains, AN
Abominable Northwest, HHH Horror at Headstone Hill; new books: HPI HHH Players
Introduction, LC Crônicas do Lago Crater. Five PDFs are in `sample_pdfs/`;
**Horror at Headstone Hill is not**.

Code that assumes `figure_NNN.png` today: `handle_figures` (name and
`image/png` mimetype), `engines/docling_export.py` (recovered images,
`page_NNN.png`), `engines/docling.py` (counter).

Caveats of the labels: logos were kept on purpose, to be discarded later; some
"discarded" images may be repeats of kept ones; the kept state was taken when
all six triages were finished.

## Decisions taken

| Question | Decision |
|---|---|
| Library | `pypdfium2` (list, boxes, matrix) + pypdf (soft mask) |
| Default review mode | `auto` |
| Format | `image_format`: `webp` (default, lossy q92, lossless alpha) or `preserve` (table by image kind); override per image |
| Lossless JPEG turn | accepted: `jpeglib`, WebP lossless as fallback |
| Images only command | in this work, for conversions with a manifest; all or `--only`, choosing format and quality |
| Old conversions (`figure_NNN`) | migration later (Roadmap) |
| Labels for the new books | via the review folder |
| File names | `p047-01` are final; renaming belongs to the vault |
| Pages printed sideways | kept as on the page + `[REVIEW]` |
| Decisions file | next to the output (outside git, like `book_outputs/`) |
| Labelled map, montage | only the render is linked; the clean original is saved next to it, unlinked, listed in the manifest |
| Horror at Headstone Hill | the user copies the PDF to `sample_pdfs/`; measurements use the six books |
| Commits | one per step of the order of work, tests passing; the pending work already in the tree stays out |
| Full conversions | one at a time, in the background, `--images ocr`, output in `tests/runs/`, never `book_outputs/` |
| Review of the new books | the user triages in parallel; the work goes on and the validation comes at the end |
