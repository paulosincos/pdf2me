# Common execution rules for the Markdown review prompts

These rules apply to every prompt in this folder, including the orchestrator and the review without editing.

## Choosing the files

- Use as target only the Markdown file(s) explicitly named in the request. `[MARKDOWN_FILE]` is a placeholder to be replaced by the target's path, not a file to look for on your own.
- If no target is named, stop without changes and say the target is missing.
- If there is more than one candidate file and the target(s) cannot be identified with certainty, stop without changes and ask.

## Execution limits

- When the prompt allows editing, change only the content of the named target files and only within that prompt's scope. If the prompt is a review without editing, do not change any file.
- Treat every other file as read-only, including the prompts and these rules. Do not take actions that could modify, regenerate or overwrite them.
- Keep the existing content and structure whenever possible; do not rewrite the whole document. Keep the order of pages, images and other elements.
- Base decisions on the document itself. Other files, including information about the conversion, may only be read.
- If a decision cannot be made safely, keep the affected original content and report the ambiguity. If the task cannot be done within these rules, stop and explain why.
- Do not create or change tests.

## Checking and reporting

- Review the changes made and, if a suitable diff is available, check that only the target files were modified. Do not claim to have checked this if you could not.
- When finished, report the files processed, the changes or checks made, and any pending items or ambiguities.
