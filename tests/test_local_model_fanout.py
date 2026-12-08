#!/usr/bin/env python3
"""Tests for tools/local_model_fanout.py.

The host-resolution cases are the ones that actually bit: this box exports
OLLAMA_HOST=0.0.0.0, a bind address with no port, and taking it literally makes every run
report "no models reachable" while `ollama` works fine by hand.

Run: python3 tests/test_local_model_fanout.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))

import local_model_fanout as f  # noqa: E402


def test_resolve_host():
    cases = [
        ("0.0.0.0", "http://127.0.0.1:11434"),          # bind address -> loopback
        ("0.0.0.0:11500", "http://127.0.0.1:11500"),    # bind address, explicit port
        ("127.0.0.1:12345", "http://127.0.0.1:12345"),  # bare host:port
        ("http://localhost:9000", "http://localhost:9000"),
        ("::", "http://127.0.0.1:11434"),                # bare IPv6 wildcard
        ("[::1]:11434", "http://[::1]:11434"),           # real IPv6 loopback
        ("", "http://127.0.0.1:11434"),                 # unset -> daemon default
    ]
    bad = [(raw, want, got) for raw, want in cases
           for got in [f.resolve_host(raw)] if got != want]
    return ("resolve_host maps bind addresses to loopback", not bad), bad


def test_offline_probe():
    saved = f.HOST
    try:
        f.HOST = "http://127.0.0.1:1"       # nothing listens here
        got = f.installed(timeout=2)
        rc = f.main(["--list"])
    finally:
        f.HOST = saved
    return ("an unreachable daemon yields [] and exit 2", got == [] and rc == 2), (got, rc)


class Handler(BaseHTTPRequestHandler):
    calls = []

    def log_message(self, *a):      # keep the test output clean
        pass

    def do_GET(self):
        body = json.dumps({"models": [{"name": "stub-a"}, {"name": "stub-b"}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        payload = json.loads(self.rfile.read(n) or b"{}")
        Handler.calls.append(payload)
        body = json.dumps({"response": "answer from %s" % payload.get("model"),
                           "eval_count": 7, "done_reason": "stop"}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def test_fanout_against_stub():
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    saved = f.HOST
    try:
        with tempfile.TemporaryDirectory() as d:
            prompt = os.path.join(d, "p.txt")
            with open(prompt, "w", encoding="utf-8") as fh:
                fh.write("say something")
            out = os.path.join(d, "out")
            rc = f.main(["--host", "http://127.0.0.1:%d" % port,
                         "--prompt-file", prompt, "--models", "stub-a,missing-model",
                         "--out-dir", out, "--timeout", "10"])
            files = sorted(os.listdir(out)) if os.path.isdir(out) else []
            manifest = json.load(open(os.path.join(out, "manifest.json"))) \
                if "manifest.json" in files else {}
            text = open(os.path.join(out, "stub-a.md"), encoding="utf-8").read() \
                if "stub-a.md" in files else ""
    finally:
        f.HOST = saved
        srv.shutdown()

    checks = [
        ("run succeeds with one installed model", rc == 0),
        ("answer file written per model", "stub-a.md" in files),
        ("manifest records the model", [m.get("model") for m in manifest.get("models", [])] == ["stub-a"]),
        ("answer text is kept", "answer from stub-a" in text),
        ("missing model is skipped, not sent", [c.get("model") for c in Handler.calls] == ["stub-a"]),
        ("temperature is pinned to 0", all((c.get("options") or {}).get("temperature") == 0
                                           for c in Handler.calls)),
        ("models are unloaded after answering", all(c.get("keep_alive") == "0" for c in Handler.calls)),
        ("streaming is off (one JSON reply)", all(c.get("stream") is False for c in Handler.calls)),
    ]
    bad = [n for n, ok in checks if not ok]
    print("\n".join("  %-42s %s" % (n, "PASS" if ok else "FAIL") for n, ok in checks))
    return ("fan-out writes one answer per installed model", not bad), bad


def main():
    results = []
    for fn in (test_resolve_host, test_offline_probe, test_fanout_against_stub):
        ok, detail = fn()
        results.append((fn.__name__ + ": " + ok[0], ok[1], detail))
        if fn is not test_fanout_against_stub:
            print("%-52s %s" % (ok[0], "PASS" if ok[1] else "FAIL"))
    failed = [name for name, ok, _ in results if not ok]
    for name, ok, detail in results:
        if not ok:
            print("  DETAIL %s -> %r" % (name, detail))
    print("\n%d/%d test(s) passed" % (len(results) - len(failed), len(results)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
