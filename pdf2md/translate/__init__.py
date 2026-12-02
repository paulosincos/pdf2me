"""Translation of a converted Markdown EN -> PT with the official glossary
(README.md, "Translation").

- ``blocks``: the Markdown as segments (translatable text + the markup around
  it), reassembled byte for byte;
- ``protect``: inline markup replaced by tags the model must keep;
- ``lookup``: the glossary terms found in a text;
- ``direct``: translation without the model (only glossary terms and numbers);
- ``model``: prompt, call and answer parsing;
- ``checks``: automatic checks of a translation;
- ``cache``: answers stored per segment.
"""
