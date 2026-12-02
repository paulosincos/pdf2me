"""Steps of the translation (config ``translate``, command ``translate``;
README.md, "Glossary and translation"). They pass the segments along in ``ctx.data["segments"]``
and only the last one (``assemble_translation``) changes the document."""

from . import (  # noqa: F401
    assemble_translation, check_translation, glossary_lookup, split_segments, translate_direct,
    translate_model,
)
