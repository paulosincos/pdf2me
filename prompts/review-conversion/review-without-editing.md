# Prompt: review a Markdown without editing

Before any execution or change, read in full and follow the [common rules](common-rules.md), resolving the link relative to this prompt's folder. If that file cannot be found or read, stop without doing the task or changing files and report the problem.

Review `[MARKDOWN_FILE]` without editing any file.

- Check whether split paragraphs remain (a block ending without punctuation followed by a block starting in lowercase), headings glued to paragraphs or obvious OCR noise, and that no real word was removed or changed.
- Check that the headings have a consistent hierarchy and that clearly split headings were joined.
- Check that headings written entirely in capitals were standardized, with no undue change to ordinary text.
- Confirm that the `` `📄 Pág. N` `` markers have no added anchors and that the order of pages, images and other elements was kept.
- If a suitable diff is available, check that only the target Markdown file was changed.

Give a short summary of the items checked and of the pending items or ambiguities. Make no changes; if you find a problem, describe it so that one of the editing prompts can be run separately.
