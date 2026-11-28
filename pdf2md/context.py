"""Shared state of one conversion run."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .report import Report


@dataclass
class Context:
    pdf_path: Path | None
    config: dict
    offset: int = 0
    output_dir: Path | None = None
    pages: tuple[int, int] | None = None     # PDF page range being converted
    report: Report = field(default_factory=Report)
    data: dict[str, Any] = field(default_factory=dict)   # what steps provide/require
    intermediate: Any = None                 # engine-specific (e.g. DoclingDocument)
    output_md: Path | None = None            # final Markdown path (images go to <stem>_files/)
    _reader: Any = None
    _services: dict = field(default_factory=dict)

    @property
    def services(self) -> dict:
        """Resolved ``services`` config (defaults + overrides)."""
        if "config" not in self._services:
            from .services import resolve
            self._services["config"] = resolve(self.config)
        return self._services["config"]

    @property
    def ollama(self):
        if "ollama" not in self._services:
            from .vision.ollama import Ollama
            o = self.services["ollama"]
            self._services["ollama"] = Ollama(o["url"], o["model"], o["retries"], o["timeout"],
                                              o["max_tokens"])
        return self._services["ollama"]

    @property
    def ocr(self):
        if "ocr" not in self._services:
            from .vision.ocr import Ocr
            self._services["ocr"] = Ocr()
        return self._services["ocr"]

    @property
    def image_reader(self):
        if "reader" not in self._services:
            from .vision.reader import ImageReader
            i = self.services["images"]
            self._services["reader"] = ImageReader(
                i["mode"], self.ollama, self.ocr, self.report,
                min_ocr_letters=i["min_ocr_letters"], min_triage_score=i["min_triage_score"],
                min_ocr_agreement=i["min_ocr_agreement"], min_transcription=i["min_transcription"])
        return self._services["reader"]

    @property
    def reader(self):
        """pypdf reader of the source PDF, opened once."""
        if self._reader is None:
            if self.pdf_path is None:
                raise RuntimeError("this step needs the source PDF")
            from pypdf import PdfReader
            self._reader = PdfReader(str(self.pdf_path))
        return self._reader
