"""OCR with rapidocr (+ onnxruntime), loaded on first use, cached per image."""

from __future__ import annotations


class Ocr:
    def __init__(self):
        self._engine = None
        self._loaded = False
        self._cache: dict[int, tuple] = {}

    @property
    def engine(self):
        if not self._loaded:
            self._loaded = True
            try:
                from rapidocr import RapidOCR
                self._engine = RapidOCR(params={"Global.log_level": "error"})
            except Exception as error:
                print(f"  Aviso: OCR indisponível ({error}); títulos desenhados ficam como imagem.")
        return self._engine

    def lines(self, img):
        """[(text, score)] read by OCR, or None when OCR is not installed."""
        engine = self.engine
        if engine is None:
            return None
        if id(img) in self._cache:
            return self._cache[id(img)][1]
        import numpy as np
        try:
            r = engine(np.array(img.convert("RGB")))
            lines = list(zip(r.txts or (), r.scores or ()))
        except Exception:
            lines = []
        self._cache[id(img)] = (img, lines)   # keep img: its id must not be reused
        return lines
