"""rebuild_roll_tables - roll tables ("d20 Efeito", "2d6 Resultado", "Carta
Resultado") that the engine exported as lists/paragraphs become 2-column
Markdown tables. Handles 1d6 sub-rolls inside a row, values split from their
text and loose values left after the table. Every rebuilt table goes to
review. (README.md, "Step rules")
"""

from __future__ import annotations

import re

from ...headings import RE_TABLE_HEADER, RE_TABLE_HEADER_ONLY
from ...step import Step, register
from ...text import RE_BOX_MARK

CARDS = ("Curinga Vermelho",   # playing cards as written in the books (PT)
         "Curinga Preto", "Dois", "Três", "Quatro", "Cinco",
         "Seis", "Sete", "Oito", "Nove", "Dez", "Valete", "Dama", "Rei", "Ás")
RE_ROW = re.compile(r"^(?:-\s+)?([-+]?\d+(?:\s*[-–/]\s*[-+]?\d+)*(?:\+X)?)\s+(\S.*)$")
RE_SUBROLL = re.compile(r"[1-6](?:-[1-6])?")


def table_row(line: str):
    """(value, text) of a line that looks like a roll-table row, else None."""
    t = line.strip()
    m = RE_ROW.match(t)
    if m:
        return m.group(1).replace(" ", ""), m.group(2)
    t2 = t[2:] if t.startswith("- ") else t
    for card in CARDS:
        if t2 == card or t2.startswith(card + " "):
            return card, t2[len(card):].strip()
    return None


@register
class RebuildRollTables(Step):
    name = "rebuild_roll_tables"
    phase = "post"
    view = "pages"
    description = "Rebuilds roll tables that became lists."
    params = {"max_header_words": 3, "max_prefix_length": 400, "min_rows": 2}
    after = {"fix_heading_levels", "insert_missing_headings"}

    def run(self, ctx, doc):
        for page in doc.pages:
            self.rebuild_page(page.pdf_page, page.lines, ctx.report)
        return doc

    def rebuild_page(self, pg, lines, rep):
        p = self.p
        i = 0
        while i < len(lines):
            t = lines[i].strip()
            header = None
            header_end = i
            kept_headings = []
            m = RE_TABLE_HEADER.match(t)
            if t.startswith("#"):
                m = None
            if m and not table_row(t):
                header = (m.group(1), m.group(2))
            elif not t.startswith("#"):
                m1 = RE_TABLE_HEADER_ONLY.match(t)
                if m1:
                    j = i + 1
                    while j < len(lines):
                        s = lines[j].strip()
                        if not s:
                            j += 1
                        elif s.startswith("#"):         # real heading between the two halves
                            kept_headings.append(s)
                            j += 1
                        else:
                            break
                    if j < len(lines):
                        second = lines[j].strip()
                        if 0 < len(second.split()) <= p.max_header_words and not table_row(second):
                            header = (m1.group(1), second)
                            header_end = j
            if not header:
                i += 1
                continue

            # collect the rows
            j = header_end + 1
            rows, prefix, blank_run = [], [], 0
            while j < len(lines):
                s = lines[j].strip()
                if not s:
                    blank_run += 1
                    j += 1
                    continue
                if s.startswith("#") or s.startswith("|") or s.startswith("!["):
                    break
                row = table_row(s)
                sub = (row and rows and re.search(r"Role 1d6:", rows[-1][1])
                       and RE_SUBROLL.fullmatch(row[0]))
                unmarked = RE_BOX_MARK.sub("", s).strip()
                if sub:
                    # 1d6 sub-roll inside the previous row
                    rows[-1][1] += "<br>" + " ".join(prefix + [row[0] + " " + row[1]]).strip()
                    prefix = []
                elif row and prefix and re.search(r"Role 1d6:\s*$", prefix[-1]) \
                        and RE_SUBROLL.fullmatch(row[0]):
                    # "Cabeça: ... Role 1d6:" + "1-3 Cicatriz": the row value was lost
                    rows.append(["", " ".join(prefix) + "<br>" + row[0] + " " + row[1]])
                    prefix = []
                elif re.fullmatch(r"(?:-\s+)?\d+(?:-\d+)?", unmarked) \
                        and not any(not v for v, _ in rows):
                    # lone "- 11": the row text comes in the next paragraph
                    rows.append([re.sub(r"^-\s+", "", unmarked), ""])
                elif not row and rows and rows[-1][1] == "" and rows[-1][0]:
                    rows[-1][1] = s.lstrip("- ")
                elif re.fullmatch(r"\d+(?:-\d+)?", s) and any(not v for v, _ in rows):
                    # loose value left after the table ("12")
                    next(r for r in rows if not r[0])[0] = s
                elif row:
                    text = " ".join(prefix + [row[1]]).strip()
                    m2 = re.match(r"^([1-6]-[1-6])\s+(.*)$", row[1])
                    if m2 and prefix and re.search(r"Role 1d6:\s*$", prefix[-1]):
                        text = " ".join(prefix) + "<br>" + row[1]
                    rows.append([row[0], text])
                    prefix = []
                elif rows and s[:1].islower():
                    rows[-1][1] += " " + s.lstrip("- ")
                elif len(s) < p.max_prefix_length and (not rows or blank_run <= 1) and len(prefix) < 2:
                    prefix.append(s.lstrip("- "))
                else:
                    break
                blank_run = 0
                j += 1
            if len(rows) < p.min_rows:
                i += 1
                continue
            if prefix:                    # give back the lines not used
                j -= len(prefix)
            table = [f"| {header[0]} | {header[1]} |", "| --- | --- |"]
            table += [f"| {v} | {txt.replace('|', '/')} |" for v, txt in rows]
            before = [x for h in kept_headings for x in (h, "")]
            lines[i:j] = before + table + [""]
            rep.review(f"PDF p. {pg}: table rebuilt '{header[0]} | {header[1]}' "
                       f"({len(rows)} rows) - check values and continuation lines")
            i += len(before) + len(table) + 1
