"""Command line (cli.main) and the model providers: Ollama retries, Claude Code CLI
calls, provider per use (README.md, "Usage" and "Services"). No book text: a blank
PDF made here, a fake local HTTP server and a fake ``claude`` (tests/fake_claude.py)."""

import contextlib
import io
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pdf2md import cli
from pdf2md.config import ConfigError
from pdf2md.context import Context
from pdf2md.llm import LLMError
from pdf2md.llm.claude_cli import ClaudeCli
from pdf2md.llm.ollama import Ollama

FAKE_CLAUDE = Path(__file__).with_name("fake_claude.py")


class FakeOllamaServer:
    """Answers /v1/chat/completions (failing the first ``failures`` calls) and /api/tags."""

    def __init__(self, failures=0, models=("gemma:gen",)):
        state = self
        self.failures, self.calls, self.models = failures, 0, list(models)

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def reply(self, code, data):
                body = json.dumps(data).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self.reply(200, {"models": [{"name": m} for m in state.models]})

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                state.calls += 1
                if state.calls <= state.failures:
                    self.reply(500, {"error": "ocupado"})
                else:
                    self.reply(200, {"choices": [{"message": {"content": "  DRAWING  "}}]})

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def __enter__(self):
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *_exc):
        self.server.shutdown()
        self.server.server_close()


def quiet(fn, *args, **kwargs):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        result = fn(*args, **kwargs)
    return result, out.getvalue() + err.getvalue()


class TestOllama(unittest.TestCase):
    def client(self, url, retries=3):
        return Ollama(url, "gemma:gen", retries=retries, timeout=5, retry_waits=(0, 0))

    def test_retries_then_answers(self):
        with FakeOllamaServer(failures=2) as srv:
            answer, log = quiet(self.client(srv.url).ask, "pergunta")
        self.assertEqual(answer, "DRAWING")
        self.assertEqual(srv.calls, 3)
        self.assertEqual(log.count("retrying"), 2)

    def test_gives_up_after_retries(self):
        with FakeOllamaServer(failures=5) as srv, self.assertRaises(Exception):
            quiet(self.client(srv.url, retries=2).ask, "pergunta")
        self.assertEqual(srv.calls, 2)

    def test_check(self):
        with FakeOllamaServer(models=("gemma:gen", "qwen:gen")) as srv:
            self.client(srv.url).check()
            with self.assertRaises(LLMError):
                Ollama(srv.url, "does-not-exist").check()

    def test_check_without_server(self):
        with FakeOllamaServer() as srv:
            url = srv.url
        with self.assertRaises(LLMError):
            Ollama(url, "gemma:gen").check()     # server already closed

    def test_cache_name_is_the_bare_model(self):
        # keeps the translation caches made before there were other providers
        self.assertEqual(Ollama("http://x", "gemma:gen").cache_name, "gemma:gen")


class FakeClaudeCli(ClaudeCli):
    """Runs tests/fake_claude.py with the arguments the real CLI would get."""

    def executable(self):
        return "claude"

    def arguments(self, system, with_images):
        return [sys.executable, str(FAKE_CLAUDE)] + super().arguments(system, with_images)[1:]


class TestClaudeCli(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.log = Path(self.dir.name) / "calls.json"
        self.env = {"FAKE_CLAUDE_LOG": str(self.log), "FAKE_CLAUDE_MODE": "ok"}
        self.old_env = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)

    def tearDown(self):
        for k, v in self.old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.dir.cleanup()

    def calls(self):
        return json.loads(self.log.read_text(encoding="utf-8"))

    def client(self, **kw):
        return FakeClaudeCli(model="sonnet", retry_waits=(0, 0), **kw)

    def test_text_call(self):
        answer, log = quiet(self.client().chat, "Traduza: ação", system="Você traduz.",
                            temperature=0.0, seed=1)
        self.assertEqual(answer, "resposta: Traduza: ação")      # stripped, UTF-8 both ways
        call, = self.calls()
        argv = call["argv"]
        self.assertEqual(argv[argv.index("--tools") + 1], "")     # no tools without images
        self.assertEqual(argv[argv.index("--system-prompt") + 1], "Você traduz.")
        self.assertEqual(argv[argv.index("--model") + 1], "sonnet")
        self.assertEqual(argv[argv.index("--setting-sources") + 1], "")
        self.assertNotIn("--effort", argv)
        self.assertEqual(call["files"], {})                      # empty folder: no CLAUDE.md
        self.assertFalse(Path(call["cwd"]).exists())              # deleted after the call
        self.assertIn("ignores seed, temperature", log)

    def test_image_call_uses_a_temporary_png_and_deletes_it(self):
        from PIL import Image
        img = Image.new("RGB", (40, 20), "white")
        answer, _ = quiet(self.client(effort="low").describe_image, img, "Transcribe.")
        call, = self.calls()
        argv = call["argv"]
        self.assertEqual(argv[argv.index("--tools") + 1], "Read")
        self.assertEqual(argv[argv.index("--effort") + 1], "low")
        self.assertEqual(list(call["files"]), ["image_1.png"])
        self.assertGreater(call["files"]["image_1.png"], 0)
        self.assertIn("image_1.png", call["prompt"])
        self.assertTrue(call["prompt"].endswith("Transcribe."))
        self.assertFalse(Path(call["cwd"]).exists())
        self.assertTrue(answer.startswith("resposta:"))

    def test_errors_retry_then_raise_and_still_delete(self):
        from PIL import Image
        for mode in ("error", "crash"):
            with self.subTest(mode=mode):
                self.log.unlink(missing_ok=True)
                os.environ["FAKE_CLAUDE_MODE"] = mode
                with self.assertRaises(LLMError):
                    quiet(self.client(retries=2).describe_image, Image.new("RGB", (8, 8)), "x")
                calls = self.calls()
                self.assertEqual(len(calls), 2)
                self.assertFalse(any(Path(c["cwd"]).exists() for c in calls))

    def test_timeout_deletes_the_folder(self):
        os.environ["FAKE_CLAUDE_MODE"] = "slow"
        with self.assertRaises(LLMError):
            quiet(self.client(retries=1, timeout=3).ask, "x")
        call, = self.calls()
        self.assertFalse(Path(call["cwd"]).exists())

    def test_missing_command_and_bad_effort(self):
        with self.assertRaises(LLMError):
            ClaudeCli(command="no-such-claude-command").check()
        with self.assertRaises(LLMError):
            ClaudeCli(effort="huge")

    def test_cache_name_has_the_provider(self):
        self.assertEqual(ClaudeCli(model="sonnet").cache_name, "claude_cli:sonnet")


class TestProviderPerUse(unittest.TestCase):
    def ctx(self, **llm):
        return Context(pdf_path=None, config={"services": {"llm": llm}})

    def test_default_is_ollama_for_every_use(self):
        ctx = self.ctx()
        for role in ("images", "text", "translate"):
            self.assertIsInstance(ctx.llm(role), Ollama)
        self.assertIs(ctx.llm("images"), ctx.llm("text"))         # one client per provider

    def test_one_use_on_claude(self):
        ctx = self.ctx(translate="claude_cli")
        self.assertIsInstance(ctx.llm("translate"), ClaudeCli)
        self.assertIsInstance(ctx.llm("images"), Ollama)
        ctx = self.ctx(provider="claude_cli", images="ollama")
        self.assertIsInstance(ctx.llm("text"), ClaudeCli)
        self.assertIsInstance(ctx.llm("images"), Ollama)

    def test_unknown_provider(self):
        for llm in ({"provider": "gpt"}, {"translate": "gpt"}, {"provider": ""}):
            with self.subTest(llm=llm), self.assertRaises(ConfigError):
                _ = self.ctx(**llm).services


class TestCli(unittest.TestCase):
    def setUp(self):
        from pypdf import PdfWriter
        self.dir = tempfile.TemporaryDirectory()
        self.tmp = Path(self.dir.name)
        writer = PdfWriter()
        for _ in range(3):
            writer.add_blank_page(width=300, height=400)
        self.pdf = self.tmp / "book.pdf"
        with open(self.pdf, "wb") as f:
            writer.write(f)
        self.md = self.tmp / "book.md"
        self.md.write_text("`📄 Pág. 1`\n\n## Habilidades Especiais:\n\nTexto comum do livro.\n",
                           encoding="utf-8")

    def tearDown(self):
        self.dir.cleanup()

    def post(self, *extra):
        out = self.tmp / "out.md"
        code, log = quiet(cli.main, ["post", str(self.md), "--pdf", str(self.pdf), "-o", str(out), *extra])
        return code, out, log

    def test_post_writes_markdown_and_review_only_report(self):
        code, out, log = self.post()
        self.assertEqual(code, 0, log)
        self.assertIn("**Habilidades Especiais:**", out.read_text(encoding="utf-8"))
        report = out.with_suffix(".report.txt").read_text(encoding="utf-8")
        self.assertTrue(report.startswith("# "))
        self.assertNotIn("label in bold", report)       # automatic change: omitted

    def test_post_report_all(self):
        code, out, log = self.post("--report", "all")
        self.assertEqual(code, 0, log)
        report = out.with_suffix(".report.txt").read_text(encoding="utf-8")
        self.assertIn("label in bold", report)
        self.assertFalse(report.startswith("# "))

    def test_set_and_disable(self):
        code, out, log = self.post("--disable", "fix_heading_levels")
        self.assertEqual(code, 0, log)
        self.assertIn("## Habilidades Especiais:", out.read_text(encoding="utf-8"))

    def test_config_errors_exit_2(self):
        for extra in (["--set", "no_such_step.x=1"], ["--set", "fix_heading_levels.no_such_param=1"],
                      ["--offset", "abc"]):
            with self.subTest(extra=extra):
                code, _out, log = self.post(*extra)
                self.assertEqual(code, 2)
                self.assertIn("Error:", log)

    def test_config_command(self):
        # "config" shows the merged config; step parameters are validated only when
        # the pipeline is built (convert/post): see test_config_errors_exit_2
        code, log = quiet(cli.main, ["config", "--set", "no_such_step.x=1"])
        self.assertEqual(code, 2)                  # unknown step: refused already here
        code, log = quiet(cli.main, ["config", "--report", "all"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(log)["report"], {"level": "all"})

    def test_provider_and_model_options(self):
        code, log = quiet(cli.main, ["config", "--model", "qwen:gen"])
        self.assertEqual(code, 0, log)
        self.assertEqual(json.loads(log)["services"], {"ollama": {"model": "qwen:gen"}})
        code, log = quiet(cli.main, ["config", "--provider", "claude_cli", "--model", "opus"])
        self.assertEqual(code, 0, log)
        self.assertEqual(json.loads(log)["services"], {"llm": {"provider": "claude_cli"},
                                                       "claude_cli": {"model": "opus"}})
        code, log = quiet(cli.main, ["config", "--service", "llm.text=gpt"])
        self.assertEqual(code, 2)

    def test_steps_command(self):
        code, log = quiet(cli.main, ["steps"])
        self.assertEqual(code, 0)
        self.assertIn("warn_missing_text", log)


if __name__ == "__main__":
    unittest.main()
