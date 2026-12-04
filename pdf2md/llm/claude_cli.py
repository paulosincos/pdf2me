"""Claude Code CLI provider (``claude -p``). README.md, "Services".

Each call runs ``claude -p`` in a new empty temporary folder, deleted after the
call (also on error or timeout):

- the folder is the working directory, so the CLAUDE.md/AGENTS.md of the
  project are not loaded into the prompt; ``--setting-sources ""`` skips the
  user/project settings (hooks, permissions) and ``--strict-mcp-config`` the
  MCP servers;
- images are saved there as PNG and read by the model with the Read tool (the
  only tool enabled, and only for calls with images).

The CLI has no temperature, seed or max_tokens: answers vary between runs (the
translation cache keeps what was accepted).
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from .base import LLM, LLMError

DEFAULT_SYSTEM = "Answer only with what is asked, with no preamble or comments."
IMAGE_PREFIX = ("Read the image file{s} {names} in the current folder with the Read tool, "
                "then follow the instructions below about {it}.\n\n")
EFFORTS = ("low", "medium", "high", "xhigh", "max")


def find_command(command: str) -> str | None:
    """The executable: on the PATH, or where the native installer puts it
    (``~/.local/bin``; not on the PATH of every shell)."""
    found = shutil.which(command)
    if found:
        return found
    if os.sep in command or "/" in command:
        return command if Path(command).is_file() else None
    for name in (f"{command}.exe", command):
        path = Path.home() / ".local" / "bin" / name
        if path.is_file():
            return str(path)
    return None


@contextlib.contextmanager
def temporary_folder():
    """Empty folder deleted at the end; warns if it could not be deleted."""
    folder = Path(tempfile.mkdtemp(prefix="pdf2md-claude-"))
    try:
        yield folder
    finally:
        shutil.rmtree(folder, ignore_errors=True)
        if folder.exists():
            print(f"Warning: could not delete the temporary folder {folder}", flush=True)


class ClaudeCli(LLM):
    provider = "claude_cli"
    supports = frozenset()

    def __init__(self, command: str = "claude", model: str = "sonnet", retries: int = 2,
                 timeout: float = 300, effort: str = "", retry_waits=(5, 15)):
        super().__init__(model, retries, retry_waits)
        if effort and effort not in EFFORTS:
            raise LLMError(f"services.claude_cli.effort must be one of {', '.join(EFFORTS)} or '', "
                           f"got {effort!r}")
        self.command, self.timeout, self.effort = command, timeout, effort
        self._exe: str | None = None

    def executable(self) -> str:
        if self._exe is None:
            self._exe = find_command(self.command)
            if self._exe is None:
                raise LLMError(f"Claude Code CLI not found ('{self.command}'); install it or give the "
                               f"path in services.claude_cli.command")
        return self._exe

    def arguments(self, system: str | None, with_images: bool) -> list[str]:
        args = [self.executable(), "-p", "--output-format", "json", "--model", self.model,
                "--system-prompt", system or DEFAULT_SYSTEM,
                "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands",
                "--no-session-persistence"]
        if with_images:
            args += ["--tools", "Read", "--allowedTools", "Read"]
        else:
            args += ["--tools", ""]
        if self.effort:
            args += ["--effort", self.effort]
        return args

    def _chat(self, text, images, system, options):
        with temporary_folder() as folder:
            if images:
                names = [f"image_{n}.png" for n in range(1, len(images) + 1)]
                for img, name in zip(images, names):
                    img.save(folder / name, format="PNG")
                text = IMAGE_PREFIX.format(s="s" if len(names) > 1 else "", names=", ".join(names),
                                           it="them" if len(names) > 1 else "it") + text
            try:
                done = subprocess.run(self.arguments(system, bool(images)), input=text,
                                      capture_output=True, text=True, encoding="utf-8",
                                      errors="replace", timeout=self.timeout, cwd=folder)
            except subprocess.TimeoutExpired:
                raise LLMError(f"claude did not answer in {self.timeout} s") from None
        try:
            data = json.loads(done.stdout)
        except json.JSONDecodeError:
            raise LLMError(f"claude exited with code {done.returncode}: "
                           f"{(done.stderr or done.stdout).strip()[:300]}") from None
        if data.get("is_error") or done.returncode != 0:
            raise LLMError(f"claude answered with an error: {str(data.get('result'))[:300]}")
        return data.get("result") or ""

    def check(self) -> None:
        """Stops early if the CLI is missing or does not start (no model call)."""
        try:
            done = subprocess.run([self.executable(), "--version"], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=60)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise LLMError(f"could not run the Claude Code CLI: {error}") from None
        if done.returncode != 0:
            raise LLMError(f"Claude Code CLI failed: {(done.stderr or done.stdout).strip()[:300]}")
