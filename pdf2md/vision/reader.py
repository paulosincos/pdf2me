"""Reads a figure: transcription (Markdown) or "DESENHO" (drawing).

Modes (``services.images.mode``; old ``--imagens``), PDF2MD.md §5.15:

- ``auto``: OCR triage. No readable text = drawing (model not called); a lot of
  text = the model transcribes and OCR checks the transcription;
- ``ocr``: never calls the model; images with text are transcribed by OCR;
- ``model``: the model (through Docling) looks at every figure.
"""

from __future__ import annotations

import re

from ..text import normalize

DRAWING = "DESENHO"
PROMPT_TRIAGE = (
    "Analise esta imagem com atenção. "
    "Se ela contiver texto legível (parágrafos, tabelas, quadros, listas ou diagramas com palavras), "
    "transcreva TODO o texto visível na ordem correta de leitura em Markdown, mesmo que haja ilustrações junto. "
    "Ignore palavras ou pedaços de palavras cortados nas bordas da imagem: eles pertencem ao texto da página ao redor, não à imagem. "
    "Responda APENAS com a palavra DESENHO somente se a imagem for puramente uma ilustração, foto ou arte sem texto relevante para leitura."
)
MODES = ("auto", "ocr", "model")


def is_valid_transcription(text: str, min_length: int = 30) -> bool:
    """True for a real transcription. False for DESENHO, empty/short answers
    (captions) and fragments of words cut at the image edge ("ing, but, m a")."""
    text = (text or "").strip()
    if not text or DRAWING in text.upper()[:40] or len(text) < min_length:
        return False
    words = re.findall(r"\w+", text)
    if len(words) < 5:
        return False
    if sum(1 for w in words if len(w) <= 3) / len(words) > 0.5:
        return False
    lines = [l for l in text.splitlines() if l.strip()]
    if len(lines) > 4 and sum(len(l.strip()) for l in lines) / len(lines) < 12:
        return False
    return True


def ocr_letters(lines, min_score: float) -> int:
    return sum(sum(c.isalpha() for c in t) for t, s in lines if s >= min_score)


def agreement(ocr_lines, transcription: str, min_score: float) -> float:
    """Share of the OCR words (4+ letters) found in the transcription."""
    words = {normalize(w) for t, s in ocr_lines if s >= min_score for w in t.split() if len(w) >= 4}
    words.discard("")
    if not words:
        return 1.0
    target = normalize(transcription)
    return sum(1 for w in words if w in target) / len(words)


class ImageReader:
    def __init__(self, mode, ollama, ocr, report, *, min_ocr_letters=40, min_triage_score=0.8,
                 min_ocr_agreement=0.5, min_transcription=30):
        if mode not in MODES:
            raise ValueError(f"services.images.mode deve ser {'/'.join(MODES)}, recebeu {mode!r}")
        self.mode, self.ollama, self.ocr, self.report = mode, ollama, ocr, report
        self.min_ocr_letters, self.min_triage_score = min_ocr_letters, min_triage_score
        self.min_ocr_agreement, self.min_transcription = min_ocr_agreement, min_transcription

    def valid(self, text: str) -> bool:
        return is_valid_transcription(text, self.min_transcription)

    def read(self, img, stats: dict, page=None, docling_description: str = "") -> str:
        def model():
            if docling_description:
                return docling_description
            try:
                answer = self.ollama.describe_image(img, PROMPT_TRIAGE)
                stats["consultas ao modelo"] = stats.get("consultas ao modelo", 0) + 1
                return answer
            except Exception as error:
                print(f"  Aviso: falha ao consultar o modelo (pág. PDF {page}): {error}")
                return ""

        if self.mode == "model":
            return model()
        lines = self.ocr.lines(img)
        if lines is None:                 # OCR not installed: back to the model
            return model() if self.mode == "auto" else DRAWING
        if ocr_letters(lines, self.min_triage_score) < self.min_ocr_letters:
            stats["desenhos pelo OCR (sem modelo)"] = stats.get("desenhos pelo OCR (sem modelo)", 0) + 1
            return DRAWING
        if self.mode == "ocr":
            stats["transcritas pelo OCR"] = stats.get("transcritas pelo OCR", 0) + 1
            self.report.review(f"Pág. PDF {page}: imagem transcrita só por OCR (confira acentos)")
            return "\n\n".join(t.strip() for t, s in lines if s >= self.min_triage_score)
        answer = model()
        if self.valid(answer):
            score = agreement(lines, answer, self.min_triage_score)
            if score < self.min_ocr_agreement:
                self.report.review(f"Pág. PDF {page}: transcrição do modelo difere do OCR "
                                   f"({score:.0%} das palavras conferem): possível alucinação")
        return answer
