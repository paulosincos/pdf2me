"""Prompt, call and answer of the translation model.

Segments go in batches (same section, up to ``batch_words`` words) as a JSON
list; the model answers with a JSON list of the same length. The section
heading and the previous translated text go along as read-only context, with
only the glossary terms found in the batch. An answer that is not a list of
the right length is a failure of the whole batch (never guessed).
"""

from __future__ import annotations

import json
import re

PROMPT_VERSION = "1"

SYSTEM = (
    "Você é tradutor profissional de livros de RPG, do inglês para o português do Brasil. "
    "Traduz com fidelidade total: não resume, não omite, não acrescenta nem explica nada."
)

RULES = """Regras:
- Português do Brasil; trate o leitor por "você".
- Use EXATAMENTE as traduções do glossário para os termos de jogo, com a mesma capitalização do original (termo com maiúscula continua com maiúscula); flexione só gênero e número quando a frase exigir.
- Termos marcados "não traduzir" ficam como estão.
- Números, dados (d6, 2d8+1) e modificadores (+2, −1) ficam idênticos.
- Mantenha exatamente as marcas <b>, </b>, <i>, </i>, <aN>, </aN> e <xN/>, no lugar correspondente.
- Responda SOMENTE com uma lista JSON de strings, com o mesmo número de itens e na mesma ordem da entrada. Nada antes ou depois."""


def build_prompt(items: list[str], section: str, previous: str, glossary: list[tuple[str, str, str]],
                 problems: list[str] | None = None) -> str:
    """``glossary``: (en, pt, status) of the terms found in the batch."""
    parts = []
    if section:
        parts.append(f"Seção do livro: {section}")
    if previous:
        parts.append("Trecho anterior, já traduzido (só para contexto; NÃO traduza de novo):\n"
                     + previous)
    if glossary:
        lines = []
        for en, pt, status in glossary:
            lines.append(f"- {en} → não traduzir" if status == "keep" else f"- {en} → {pt}")
        parts.append("Glossário oficial:\n" + "\n".join(lines))
    parts.append(RULES)
    if problems:
        parts.append("Atenção, a tentativa anterior teve estes problemas; corrija:\n"
                     + "\n".join(f"- {p}" for p in problems))
    parts.append(f"Traduza os {len(items)} itens desta lista JSON:\n"
                 + json.dumps(items, ensure_ascii=False, indent=0))
    return "\n\n".join(parts)


def parse_answer(answer: str, n: int) -> list[str] | None:
    """The JSON list of the answer, or None (wrong length, not a list...)."""
    text = answer.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    start, end = text.find("["), text.rfind("]")
    if start < 0 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(data, list) or len(data) != n or not all(isinstance(x, str) for x in data):
        return None
    return data


def max_tokens_for(items: list[str]) -> int:
    words = sum(len(x.split()) for x in items)
    return min(6000, 200 + int(words * 3.0))


__all__ = ["PROMPT_VERSION", "SYSTEM", "build_prompt", "parse_answer", "max_tokens_for"]
