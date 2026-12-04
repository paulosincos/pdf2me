"""Fake ``claude -p`` for tests/test_cli_llm.py: records the call (arguments,
working folder, its files, prompt) in the JSON file $FAKE_CLAUDE_LOG and answers
like ``--output-format json``. $FAKE_CLAUDE_MODE: ok (default), error (is_error),
crash (exit 1, no JSON), slow (sleeps 30 s)."""

import json
import os
import sys
import time
from pathlib import Path

sys.stdin.reconfigure(encoding="utf-8")
prompt = sys.stdin.read()
cwd = Path.cwd()
files = {f.name: f.stat().st_size for f in cwd.iterdir()}
log = os.environ.get("FAKE_CLAUDE_LOG")
if log:
    calls = json.loads(Path(log).read_text(encoding="utf-8")) if Path(log).is_file() else []
    calls.append({"argv": sys.argv[1:], "cwd": str(cwd), "files": files, "prompt": prompt})
    Path(log).write_text(json.dumps(calls), encoding="utf-8")
mode = os.environ.get("FAKE_CLAUDE_MODE", "ok")
if mode == "crash":
    print("boom", file=sys.stderr)
    sys.exit(1)
if mode == "slow":
    time.sleep(30)
error = mode == "error"
sys.stdout.reconfigure(encoding="utf-8")
print(json.dumps({"type": "result", "is_error": error,
                  "result": "rate limited" if error else f"  resposta: {prompt[-13:]}  "}))
sys.exit(1 if error else 0)
