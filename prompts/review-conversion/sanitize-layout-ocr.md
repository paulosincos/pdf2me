# Prompt: sanitize layout, line breaks and OCR noise

Before any execution or change, read in full and follow the [common rules](common-rules.md), resolving the link relative to this prompt's folder. If that file cannot be found or read, stop without doing the task or changing files and report the problem.

Edit the content of `[MARKDOWN_FILE]` directly to fix wrong line breaks, isolate the page markers and remove obvious OCR noise, from the start to the end of the file, keeping 100% of the original wording.

## Safety net

Before the first edit, make sure the file can be restored: if it is in a git repository with no pending changes, go ahead; otherwise create a copy `<name>.md.bak` next to the original (the only exception to the rule of changing only the target file). Never edit without one of these guarantees.

## Preservation locks

They take priority over any fix; in a conflict, preservation wins.

- Do not add words, connectives, articles, explanations or headings that are not in the text.
- Do not paraphrase or fix grammar, spelling, slang, acronyms or game terms; keep the author's words, capitalization and punctuation.
- Do not cut, summarise or omit paragraphs, lists, examples, notes or tables: the count of valid words must stay identical.
- OCR removal applies **only** to corrupted symbol characters (``, `■`, `~#&*`) or unpronounceable meaningless sequences (`xkzjqp`, `a#1@b`). Never delete real words or valid numbers.
- Do not change headings (`#`): levels and text belong to the heading prompts. Only split off a heading that is glued to a paragraph on the same line.
- Do not change YAML frontmatter, wikilinks, tags, code blocks, callouts (`> [!...]`), image links or the `` `📄 Pág. X` `` page markers.
- When in doubt (not certain it is garbage, or that two lines are the same sentence), do not change it; report it.

## Work

- **Split paragraphs:** join two consecutive text blocks (separated only by a line break or a blank line) only when the first ends without closing punctuation (`.`, `!`, `?`, `:`, `;`, or a quote or parenthesis that closes the sentence) **and** the next starts with a lowercase letter. If a word is split by an end-of-line hyphen (`mecâ-` + `nico`), join the word only when the joined form appears elsewhere in the document.
- **Element in between:** if an image, table, heading or page marker lies between the two parts, do not join them (that would change the order of the elements); report the case.
- **Merged blocks:** split off a heading or loose word that was glued to the first sentence of the following paragraph.
- **Vertical structures:** never join lines of lists (`-`, `*`, `1.`), tables (`| ... |`), quotes (`>`), verses or table-of-contents/index entries.
- **Page markers:** each `` `📄 Pág. X` `` stays alone on its line, with a blank line before and after; never inside a heading or in the middle of a sentence.
- **OCR noise:** delete only what the locks allow.

## Execution

- Go through the file in sequential blocks (about 150–200 lines) and apply each block's fixes before moving to the next; do not pile fixes up for the end.
- Continue to the last line of the file. If the start is already sanitized (for example, after a context compaction), find the first line not yet handled and resume from there, without starting over and without stopping to ask.
- At the end, confirm the last line was processed and report, as the common rules require, the changes made and the cases left unchanged because of doubt.
