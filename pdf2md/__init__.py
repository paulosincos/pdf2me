"""pdf2md - converts RPG books in PDF to Markdown (read in Obsidian).

Pipeline: pre (PDF analysis) -> engine (PDF -> intermediate) -> process
(intermediate) -> export (intermediate -> Markdown) -> post (Markdown) ->
output (final touches). Every step is enabled/disabled and parametrized by a
JSON config; see configs/default.json and docs in README.md.
"""

__version__ = "3.0.0.dev0"
