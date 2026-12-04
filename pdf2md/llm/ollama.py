"""Ollama provider (OpenAI-compatible API). README.md, "Services"."""

from __future__ import annotations

import base64
import io
import json
import urllib.request

from .base import LLM, LLMError


class Ollama(LLM):
    provider = "ollama"
    supports = frozenset({"max_tokens", "temperature", "seed", "reasoning_effort"})

    def __init__(self, url: str, model: str, retries: int = 3, timeout: float = 120,
                 max_tokens: int = 2500, retry_waits=(5, 15)):
        super().__init__(model, retries, retry_waits)
        self.url, self.timeout, self.max_tokens = url.rstrip("/"), timeout, max_tokens

    def _chat(self, text, images, system, options):
        """``reasoning_effort="none"`` turns off the "thinking" of models that
        have it (gemma4: otherwise it spends the tokens thinking and the answer
        comes back empty)."""
        content = text
        if images:
            content = [{"type": "text", "text": text}]
            for img in images:
                buffer = io.BytesIO()
                img.save(buffer, format="PNG")
                b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
                content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})
        messages = [{"role": "system", "content": system}] if system else []
        messages.append({"role": "user", "content": content})
        payload = {"model": self.model, "messages": messages, "max_tokens": self.max_tokens, **options}
        req = urllib.request.Request(f"{self.url}/v1/chat/completions",
                                     data=json.dumps(payload).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"]

    def check(self) -> None:
        """Stops early if the model does not exist (otherwise every description
        comes back empty and the images are lost)."""
        try:
            with urllib.request.urlopen(f"{self.url}/api/tags", timeout=10) as resp:
                names = [m["name"] for m in json.loads(resp.read().decode("utf-8"))["models"]]
        except Exception as error:
            raise LLMError(f"could not reach Ollama at {self.url}: {error}") from None
        if self.model not in names and f"{self.model}:latest" not in names:
            raise LLMError(f"model '{self.model}' does not exist in Ollama. Available: "
                           + ", ".join(names) + " (use --model NAME)")
