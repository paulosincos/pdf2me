# Executable prompt: orchestrate the review of a converted Markdown

Before any execution or change, read in full and follow the [common rules](common-rules.md), resolving the link relative to this prompt's folder. If that file cannot be found or read, stop without doing the task or changing files and report the problem.

Use this file as the entry point to review and fix the Markdown document(s) named in the request. Delegate each stage to the auxiliary prompts in this folder and apply them to the target document; do not just list or summarise the stages.

## Delegation and execution

For each target file, read and follow in full the auxiliary prompts below, replacing `[MARKDOWN_FILE]` with that target's path:

1. [Sanitize layout and OCR noise](sanitize-layout-ocr.md): join split paragraphs, isolate the page markers and remove only obvious OCR garbage, without touching the wording or the headings.
2. [Fix the heading hierarchy](fix-heading-hierarchy.md): infer consistent levels and join clearly split headings.
3. [Standardize heading capitalization](standardize-heading-capitalization.md): change only headings written entirely in capitals.
4. [Review without editing](review-without-editing.md): check the result after the editing stages and report pending items.

Run the stages in order and finish one stage before starting the next on the same file. If more than one target is explicitly named, process them one at a time. Keep each auxiliary prompt's criteria; delegation does not widen the editing scope.
