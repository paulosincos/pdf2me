"""Classifiers for lines the engine exported as headings but are not titles.

Port of v2 ``eh_rotulo`` / ``eh_falso_titulo`` (PDF2MD.md §5.2).
"""

from __future__ import annotations

import re

from .text import RE_BOX_MARK

# first word of a roll-table header ("d20 Efeito", "Carta Resultado", "Custo Peso")
TABLE_KEYS = r"(?:\d*d\d+|Carta|Valor|Pen\.|Bônus|Gravidade|Custo|Item)"
RE_TABLE_HEADER = re.compile(rf"^(?:#+\s+)?({TABLE_KEYS})\s+(\S.{{0,30}})$", re.I)
RE_TABLE_HEADER_ONLY = re.compile(rf"^(?:#+\s+)?({TABLE_KEYS})$", re.I)

FAKE_HEADING_WORDS = {"item", "custo peso", "item custo peso", "resultado", "efeito",
                      "lesão", "habilidade", "obstáculo", "cobertura", "veículo", "pen."}


def is_label(text: str) -> bool:
    """Block labels: 'Habilidades Especiais:', 'Perícias:', 'Nível de Medo: 4', 'FEAR LEVEL: 2'."""
    text = RE_BOX_MARK.sub("", text).strip()
    if text.endswith(":") and len(text.split()) <= 4:
        return True
    # "Nível de Medo: 4" yes; "Tabela 1-2: Raças" no (value is a name, not a number/code)
    m = re.match(r"^([^:]{2,30}):\s*([\w+\-–/]{1,6})$", text)
    if not m or len(text.split()) > 5 or re.match(r"(?i)(tabela|table|quadro)\b", m.group(1)):
        return False
    return bool(re.search(r"\d", m.group(2))) or len(m.group(2)) <= 3


def is_fake_heading(text: str) -> bool:
    """Table headers, prices and stat lines that became headings."""
    text = RE_BOX_MARK.sub("", text).strip()
    m = RE_TABLE_HEADER.match(text)
    if m and not re.match(r"(?i)d[aeo]s?\b", m.group(2)):   # "Bônus De Cobertura" is a real title
        return True
    if RE_TABLE_HEADER_ONLY.match(text):
        return True
    if re.search(r"\$\s?[\d.,]+", text):                    # price
        return True
    if re.match(r"^[\d\s.,/+\-–()]+$", text):                # numbers only
        return True
    if re.match(r"^(Movimentação|Resistência|Aparar|Atributos|Perícias)\s*:", text):
        return True
    # stat line: "For 5, Des 4, Con 1, Int -5, Sab 0, Car -4"
    if len(re.findall(r"\b[A-ZÀ-Ú][a-zà-ú]{1,3}\.?\s*[+\-–]?\d+", text)) >= 3:
        return True
    if re.match(r"^[A-Z]{1,4}\s*[\d/]+$", text):             # code + number: "ND 1/4", "CR 3"
        return True
    return text.lower() in FAKE_HEADING_WORDS
