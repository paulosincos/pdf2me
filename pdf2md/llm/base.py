"""Common interface of the model providers (README.md, "Services")."""

from __future__ import annotations

import time


class LLMError(RuntimeError):
    """The provider cannot be used (not reachable, model or command missing)."""


class LLM:
    """A model provider. Subclasses implement ``_chat`` and ``check``.

    ``supports`` lists the optional arguments of ``chat`` the provider honours;
    the others are ignored (a warning is printed once)."""

    provider = ""
    supports: frozenset[str] = frozenset()

    def __init__(self, model: str, retries: int = 3, retry_waits=(5, 15)):
        self.model, self.retries, self.retry_waits = model, retries, retry_waits
        self._warned: set[str] = set()

    @property
    def cache_name(self) -> str:
        """Name in the translation cache key; the Ollama one is the bare model
        name (keeps the caches made before there were other providers)."""
        return self.model if self.provider == "ollama" else f"{self.provider}:{self.model}"

    def chat(self, text: str, *, images=(), system: str | None = None,
             max_tokens: int | None = None, temperature: float | None = None,
             seed: int | None = None, reasoning_effort: str | None = None) -> str:
        """One question, with optional images (PIL). Optional arguments are sent
        only when given; the last failure raises to the caller."""
        given = {"max_tokens": max_tokens, "temperature": temperature, "seed": seed,
                 "reasoning_effort": reasoning_effort}
        ignored = sorted(k for k, v in given.items() if v is not None and k not in self.supports)
        new = [k for k in ignored if k not in self._warned]
        if new:
            self._warned.update(new)
            print(f"Warning: {self.provider} ignores {', '.join(new)}.", flush=True)
        options = {k: v for k, v in given.items() if v is not None and k in self.supports}
        for attempt in range(self.retries):
            try:
                return self._chat(text, list(images), system, options).strip()
            except Exception as error:
                if attempt == self.retries - 1:
                    raise
                wait = self.retry_waits[min(attempt, len(self.retry_waits) - 1)]
                print(f"Warning: {self.provider} failed ({error}); retrying in {wait} s...", flush=True)
                time.sleep(wait)

    def describe_image(self, img, prompt: str) -> str:
        return self.chat(prompt, images=[img])

    def ask(self, prompt: str, max_tokens: int = 400) -> str:
        return self.chat(prompt, max_tokens=max_tokens)

    def check(self) -> None:
        raise NotImplementedError

    def _chat(self, text: str, images: list, system: str | None, options: dict) -> str:
        raise NotImplementedError
