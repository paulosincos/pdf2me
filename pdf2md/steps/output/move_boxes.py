"""move_boxes - when a box split a sentence of the main text (A without final
punctuation, B starting in lowercase), asks the model whether A+B is one
continuous sentence. YES: joins A+B and puts the box(es) right after. NO or
doubt: changes nothing. Never runs in images mode "ocr" (the model is not
used). PDF2MD.md §5.12. Port of v2 ``mover_quadros``.
"""

from __future__ import annotations

import re
import unicodedata

from ...document import RE_PAGE_MARKER
from ...step import Step, register

PROMPT_CONTINUITY = (
    "Num livro, um quadro lateral interrompeu o texto principal. Abaixo estão o FIM de um "
    "parágrafo e o INÍCIO do texto que vem depois do quadro.\n\n"
    "FIM: «{a}»\n\nINÍCIO: «{b}»\n\n"
    "O INÍCIO é a continuação direta da mesma frase do FIM (a frase foi partida ao meio)? "
    "Responda apenas SIM ou NAO."
)


def running_text(block: str) -> bool:
    b = block.strip()
    return bool(b) and not (b.startswith(("#", ">", "|", "!", "<!--", "`📄", "- ", "* "))
                            or RE_PAGE_MARKER.match(b))


def candidates(blocks):
    """(i_a, [i_callouts], i_b): paragraph A without final punctuation, one or more
    callouts (and page markers) and a paragraph B starting in lowercase."""
    found = []
    for i, block in enumerate(blocks):
        if not block.startswith("> [!note]") or i == 0 or blocks[i - 1].startswith("> [!note]"):
            continue
        a = blocks[i - 1]
        j = i
        while j < len(blocks) and (blocks[j].startswith("> [!note]") or RE_PAGE_MARKER.match(blocks[j].strip())):
            j += 1
        if j >= len(blocks):
            continue
        b = blocks[j]
        if not (running_text(a) and running_text(b)):
            continue
        if re.search(r"[.!?:;…\"”»)\]*]\s*$", a.strip()):
            continue
        if not re.match(r"^[a-zà-ÿ(,]", b.strip()):
            continue
        found.append((i - 1, list(range(i, j)), j))
    return found


@register
class MoveBoxes(Step):
    name = "move_boxes"
    phase = "output"
    view = "text"
    engines = {"docling"}
    description = "Tira o quadro do meio de uma frase partida, se o modelo confirmar a continuidade."
    params = {"max_queries": 40, "context_chars": 300}
    after = {"box_callouts"}

    def run(self, ctx, doc):
        if ctx.services["images"]["mode"] == "ocr" or "> [!note]" not in doc.text:
            return doc
        print("Verificando quadros que partem frases (consulta ao modelo)...")
        try:   # optional: an error here must not lose hours of conversion
            doc.text = self.move(doc.text, ctx.report, ctx.ollama.ask)
        except Exception as error:
            print(f"Aviso: deslocamento de quadros falhou ({error}); quadros mantidos no lugar.")
        return doc

    def move(self, md, rep, ask):
        blocks = re.split(r"\n{2,}", md)
        found = candidates(blocks)
        if not found:
            return md
        join, queries, n = {}, 0, self.p.context_chars
        for ia, middle, ib in found:
            if queries >= self.p.max_queries:
                rep.add(f"Limite de {self.p.max_queries} consultas para mover quadros atingido; "
                        "restantes não avaliados.")
                break
            a, b = blocks[ia].strip(), blocks[ib].strip()
            queries += 1
            try:
                answer = ask(PROMPT_CONTINUITY.format(a=a[-n:], b=b[:n]))
            except Exception as error:
                rep.add(f"Quadro não movido (Ollama falhou: {error}): '{b[:50]}…'")
                continue
            r = unicodedata.normalize("NFKD", answer).encode("ascii", "ignore").decode().strip().upper()
            if re.match(r"^SIM\b", r):
                join[ia] = (middle, ib)
                rep.review(f"quadro movido para depois da frase que ele partia: '…{a[-40:]}' + '{b[:40]}…'")
            else:
                rep.add(f"Quadro mantido (modelo respondeu '{answer[:20]}'): '…{a[-40:]}' / '{b[:40]}…'")
        if not join:
            return md
        out, skip = [], set()
        for i, block in enumerate(blocks):
            if i in skip:
                continue
            if i in join:
                middle, ib = join[i]
                a, b = block.rstrip(), blocks[ib].strip()
                out.append(a[:-1] + b if re.search(r"[a-zà-ÿ]-$", a) else f"{a} {b}")
                out += [blocks[k] for k in middle]
                skip.update(middle)
                skip.add(ib)
                continue
            out.append(block)
        return "\n\n".join(out)
