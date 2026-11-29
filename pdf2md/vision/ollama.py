"""Ollama client (OpenAI-compatible API) with retries. Port of v2
``_chamar_ollama`` / ``consultar_ollama_*`` / ``verificar_modelo`` (PDF2MD.md §5.13)."""

from __future__ import annotations

import base64
import io
import json
import time
import urllib.request


class OllamaError(RuntimeError):
    pass


class Ollama:
    def __init__(self, url: str, model: str, retries: int = 3, timeout: float = 120,
                 max_tokens: int = 2500, retry_waits=(5, 15)):
        self.url, self.model = url.rstrip("/"), model
        self.retries, self.timeout, self.max_tokens = retries, timeout, max_tokens
        self.retry_waits = retry_waits

    def chat(self, content, max_tokens: int | None = None, temperature: float | None = None,
             seed: int | None = None, system: str | None = None,
             reasoning_effort: str | None = None) -> str:
        """Last failure raises to the caller. ``temperature``/``seed``/``system``/
        ``reasoning_effort`` are sent only when given (the image calls never send
        them). ``reasoning_effort="none"`` turns off the "thinking" of models
        that have it (gemma4: otherwise it spends the tokens thinking and the
        answer comes back empty)."""
        messages = [{"role": "system", "content": system}] if system else []
        messages.append({"role": "user", "content": content})
        payload = {"model": self.model, "messages": messages,
                   "max_tokens": max_tokens or self.max_tokens}
        if temperature is not None:
            payload["temperature"] = temperature
        if seed is not None:
            payload["seed"] = seed
        if reasoning_effort is not None:
            payload["reasoning_effort"] = reasoning_effort
        for attempt in range(self.retries):
            try:
                req = urllib.request.Request(f"{self.url}/v1/chat/completions",
                                             data=json.dumps(payload).encode("utf-8"),
                                             headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    return data["choices"][0]["message"]["content"].strip()
            except Exception as error:
                if attempt == self.retries - 1:
                    raise
                wait = self.retry_waits[min(attempt, len(self.retry_waits) - 1)]
                print(f"Aviso: Ollama falhou ({error}); nova tentativa em {wait} s...", flush=True)
                time.sleep(wait)

    def describe_image(self, img, prompt: str) -> str:
        buffer = io.BytesIO()
        img.save(buffer, format="PNG")
        b64 = base64.b64encode(buffer.getvalue()).decode("utf-8")
        return self.chat([{"type": "text", "text": prompt},
                          {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}}])

    def ask(self, prompt: str, max_tokens: int = 400) -> str:
        return self.chat([{"type": "text", "text": prompt}], max_tokens=max_tokens)

    def check_model(self) -> None:
        """Stops early if the model does not exist (otherwise every description
        comes back empty and the images are lost)."""
        try:
            with urllib.request.urlopen(f"{self.url}/api/tags", timeout=10) as resp:
                names = [m["name"] for m in json.loads(resp.read().decode("utf-8"))["models"]]
        except Exception as error:
            raise OllamaError(f"não foi possível falar com o Ollama em {self.url}: {error}") from None
        if self.model not in names and f"{self.model}:latest" not in names:
            raise OllamaError(f"o modelo '{self.model}' não existe no Ollama. Disponíveis: "
                              + ", ".join(names) + " (use --model NOME)")
