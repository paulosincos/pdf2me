"""Command line (cli.main) and the Ollama client retries (README.md, "Usage" and "Step rules").
No book text: a blank PDF made here and a fake local HTTP server."""

import contextlib
import io
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pdf2md import cli
from pdf2md.vision.ollama import Ollama, OllamaError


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

    def test_check_model(self):
        with FakeOllamaServer(models=("gemma:gen", "qwen:gen")) as srv:
            self.client(srv.url).check_model()
            with self.assertRaises(OllamaError):
                Ollama(srv.url, "does-not-exist").check_model()

    def test_check_model_without_server(self):
        with FakeOllamaServer() as srv:
            url = srv.url
        with self.assertRaises(OllamaError):
            Ollama(url, "gemma:gen").check_model()     # server already closed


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

    def test_steps_command(self):
        code, log = quiet(cli.main, ["steps"])
        self.assertEqual(code, 0)
        self.assertIn("warn_missing_text", log)


if __name__ == "__main__":
    unittest.main()
