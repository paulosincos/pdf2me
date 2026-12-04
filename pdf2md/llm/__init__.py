"""Model providers (Ollama, Claude Code CLI) behind one interface, chosen per
use (config section ``services.llm``). README.md, "Services"."""

from __future__ import annotations

from .base import LLM, LLMError

PROVIDERS = ("ollama", "claude_cli")
ROLES = ("images", "text", "translate")   # figures; short questions (move_boxes); translation


def provider_for(services: dict, role: str) -> str:
    """Provider of a use: ``services.llm.<role>``, else ``services.llm.provider``."""
    if role not in ROLES:
        raise ValueError(f"unknown model use {role!r} (available: {', '.join(ROLES)})")
    llm = services["llm"]
    name = llm[role] or llm["provider"]
    if name not in PROVIDERS:
        key = f"services.llm.{role}" if llm[role] else "services.llm.provider"
        raise LLMError(f"{key} must be one of {', '.join(PROVIDERS)}, got {name!r}")
    return name


def make(services: dict, provider: str) -> LLM:
    if provider == "ollama":
        from .ollama import Ollama
        o = services["ollama"]
        return Ollama(o["url"], o["model"], o["retries"], o["timeout"], o["max_tokens"])
    if provider == "claude_cli":
        from .claude_cli import ClaudeCli
        c = services["claude_cli"]
        return ClaudeCli(c["command"], c["model"], c["retries"], c["timeout"], c["effort"])
    raise LLMError(f"unknown provider {provider!r} (available: {', '.join(PROVIDERS)})")


__all__ = ["LLM", "LLMError", "PROVIDERS", "ROLES", "make", "provider_for"]
