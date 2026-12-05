# Prompt: fix the heading hierarchy

Before any execution or change, read in full and follow the [common rules](common-rules.md), resolving the link relative to this prompt's folder. If that file cannot be found or read, stop without doing the task or changing files and report the problem.

Edit the content of `[MARKDOWN_FILE]` directly to fix only the structure of the headings.

## Work

- Infer the right level of each heading (`#`, `##`, `###` etc.) from the available evidence, such as numbering, textual hierarchy, neighbouring headings and, when there is one, the table of contents.
- Use the table of contents as evidence, not as a complete source. Do not drop or demote headings just because they are not in it.
- Detect headings split over two lines that became two consecutive headings. Join the parts when there is enough evidence that they form a single heading; keep distinct headings when the split is intentional.
- Do not invent levels or merge ordinary text with headings. When the evidence is not enough, keep the text and take the most conservative reading.
