# Executable prompt: review a translated Markdown (EN → PT-BR)

Review and fix the Portuguese translation `[TRANSLATED_MARKDOWN]` (`<name>.pt.md`) against its English source `[SOURCE_MARKDOWN]` (`<name>.md`), using the translation report `[TRANSLATION_REPORT]` (`<name>.pt.report.txt`, when it exists) and the glossary `glossary/glossary.tsv`. The books are read as a source of rules and reference: **faithfulness to the original matters more than style**.

## Files

- Use only the files named in the request; the bracketed names are placeholders, not files to look for. If the translation or its source is missing, or cannot be identified with certainty, stop without changes and ask.
- Edit **only** `[TRANSLATED_MARKDOWN]`. The source, the report, the glossary, the translation cache (`.translation_cache/`), the images and every other file are read-only.
- Before the first edit, make sure the translation can be restored: if it is in a git repository with no pending changes, go ahead; otherwise create `<name>.pt.md.bak` next to it.

## Preservation locks

They take priority over any fix; in a conflict, keep the current text and report it.

- **No invented content.** Do not add words, explanations or details that are not in the English source. Do not "repair" the source: where it has conversion garbage (OCR misreadings such as a meaningless word in a map legend, spaced letters, a sentence fragment), the translation must not guess what was meant; keep the garbage translated literally or untranslated and report it.
- **Structure is fixed.** Keep page markers (`` `📄 Pág. X` ``), image links, heading levels, list markers, table layout, callouts and the order of all elements exactly as in the translation. A sentence split by an image or page marker stays split; do not move words across it.
- **Glossary terms win.** A term with an official translation in the glossary (status `official` or `reviewed`) keeps that translation, with inflection allowed (gender, number, contracted article). Do not replace it with a synonym you prefer.
- **Numbers and dice are facts.** Values, dice (`2d6+1`), modifiers, distances, prices and page references must match the source. Only the decimal separator may follow Portuguese use (`12.5` → `12,5`).
- **No rewriting for style.** Change a sentence only to fix one of the problems listed under Work; keep the rest of the translator's wording.

## Work

Compare the translation with the source paragraph by paragraph, in order, to the end of the file. Fix each problem in the file as you find it, then move on. The examples below only illustrate each kind of problem; apply the same reasoning to whatever the book is about.

1. **Untranslated text.** Paragraphs or list items still in English. The report marks them `[REVIEW] translation refused ... kept the original` and shows the model's attempt; review the attempt and, if it is right, use it. A refusal is often a false positive of the glossary check on a proper name (see item 4).
2. **Meaning errors.** Idioms translated word for word (`a piece of cake` = "moleza", not "um pedaço de bolo"; `once in a blue moon` = "muito raramente"), false friends (`actually` = "na verdade", not "atualmente"; `pretend` = "fingir", not "pretender"; `deputy` = "ajudante"/"auxiliar", not "deputado"; `eventually` = "por fim", not "eventualmente"), words with more than one sense read in the wrong one (`sage` the plant vs. the wise man; `bank` of a river vs. of money), and sentences whose subject or logic changed.
3. **Leftover English.** English words left in Portuguese sentences when they are not names or established loanwords (a common noun, a title, a job, an informal word copied as it was). Game and setting terms follow the glossary.
4. **Proper names.** Names of people, places, groups, businesses and publications must be handled the same way everywhere:
   - Keep a name in English unless the glossary or the official book gives a Portuguese form. A glossary term that only appears *inside* a name (`Wolf` in a character called "Grey Wolf", `Dragon` in a gang called "the Red Dragons", `River` in a place called "Stone River") does not force a translation of the name.
   - Never leave a half-translated name (part English, part Portuguese) or two forms of the same name in the book (the English form in one place and a translated form in another).
   - Report each such case as a glossary suggestion (status `keep` for the name); do not edit the glossary.
5. **Context-dependent terms.** A glossary term may have another sense in context: a word the game uses for a rule, a role or a title (e.g. the name given to the game master) may also appear in its everyday sense, which needs its everyday translation. Fix only when the context is unambiguous; otherwise report.
6. **Gender and agreement.** Pronouns and agreement must follow the source and the character: a character referred to as "he" must not become feminine because of a name that looks feminine in Portuguese, and vice versa; a generic "hero" referred to as "she" in the source may become "heroína". Check adjective/noun agreement.
7. **Punctuation and typography.** A hyphen used as a dash in the source (`improvements-including`) becomes a spaced em dash in Portuguese (" — "); Portuguese decimal comma; quotes as in the rest of the book. Conversion leftovers such as `&amp;` stay as they are unless the translation already replaced them (be consistent within the book).
8. **Consistency.** The same English term or phrase gets the same translation across the book (one translation for each job, title, creature or place type, not two alternating synonyms).

## When in doubt

Keep the current text and report it with the line, the source sentence, the current translation and the suggested fix. Doubtful cases include: possible errors in the source itself, names without an official form, terms the glossary does not cover, and any fix that would need words not present in the source.

## Report

When finished, confirm the last line was reviewed and report, in the user's language:

- the files processed and whether a backup was made;
- the fixes made, grouped by the categories above, with a few examples each;
- the pending cases (doubts) with line numbers;
- **glossary suggestions**: rows to add or change (`en`, `pt`, `status`, reason), e.g. a proper name with status `keep`; the user decides and edits the glossary;
- **source problems** found (conversion garbage, split paragraphs) to be fixed with the `prompts/review-conversion` prompts before translating again.
