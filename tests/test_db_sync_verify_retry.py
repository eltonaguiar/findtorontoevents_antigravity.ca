"""Regression tests for the db-sync-to-mirror *verify* step and its reused runner (2026-12-24).

Why this file exists
--------------------
Run 51578287291 (2026-12-24 11:53Z) exported nothing: the step
``Verify export script deployed`` made a single ``curl`` against
``https://findtorontoevents.ca/db_export_tmp.php?...&db=__ping__``, got
``HTTP 500`` with the host's generic cPanel ``Server error!`` page, and exited 1
in under a second. ``Export``, ``Upload`` and ``Import`` were all skipped, so the
mirror took another day off.

That 500 was not a property of the file: ``scripts/db_export_runner.php`` has not
changed since ``cac85a330`` (2026-12-22T16:08Z), and the same bytes pinged fine
at 07:05Z in run 51532448291. The step immediately *above* it (the import
permission probe) already retries this same shared host four times with backoff,
because it learned the same lesson earlier. The verify step never did.

The second half of the same run is the reused-runner leak: this is a self-hosted
runner, ``/tmp`` survives between runs, and "Reset reused runner workspace" only
resets ``$GITHUB_WORKSPACE``. The export step was skipped, yet the ``always()``
Summary step read a *previous* run's ``/tmp/db_sync_status.json`` and reported
"6/8 exported cleanly", listing that older run's per-database errors. The Upload
step globs ``/tmp/db_sync/*.b64gz``, so a stale dump can be mirrored as today's
data. Both the dumps directory and the status file are now cleared first.

Like ``tests/test_db_sync_export_budget.py`` these tests parse the workflow as
text (no PyYAML dependency) and execute the real embedded Python block against a
stubbed ``urllib.request.urlopen``.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import re
import textwrap
import urllib.error
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = REPO_ROOT / ".github" / "workflows" / "db-sync-to-mirror.yml"
VERIFY_STEP = "Verify export script deployed"
EXPORT_STEP = "Export databases from findtorontoevents.ca"

SERVER_ERROR_HTML = (
    '<?xml version="1.0" encoding="UTF-8"?>\n'
    '<!DOCTYPE html PUBLIC "-//W3C//DTD XHTML 1.0 Strict//EN"'
    ' "http://www.w3.org/TR/xhtml1/DTD/xhtml1-strict.dtd">\n'
    '<html><head><title>Server error!</title></head><body>'
    '<h1>Server error!</h1></body></html>'
)


def _workflow_text() -> str:
    assert WORKFLOW.exists(), f"missing {WORKFLOW}"
    return WORKFLOW.read_text(encoding="utf-8")


def _step_text(name: str) -> str:
    text = _workflow_text()
    assert name in text, f"step {name!r} is gone from the workflow"
    start = text.index(name)
    nxt = re.search(r"\n      - name: ", text[start:])
    return text[start:start + nxt.start()] if nxt else text[start:]


def _verify_code() -> str:
    """The python heredoc of the verify step, as it will run in CI."""
    block = _step_text(VERIFY_STEP)
    m = re.search(r"<<'PYEOF'\n(.*?)\n[ \t]*PYEOF", block, re.S)
    assert m, "the verify step is no longer a retrying python block (single curl again?)"
    return textwrap.dedent(m.group(1))


class _Resp(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Endpoint:
    """Fake export script endpoint: a scripted list of replies, in order."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []

    def __call__(self, req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        self.requests.append(url)
        assert "db=__ping__" in url, url
        kind, payload = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if kind == "http":
            raise urllib.error.HTTPError(url, payload[0], "boom", {}, io.BytesIO(payload[1].encode()))
        if kind == "transport":
            raise urllib.error.URLError(payload)
        return _Resp(payload.encode())


def _run_verify(monkeypatch, replies):
    """Execute the workflow's real verify block against the scripted endpoint."""
    endpoint = _Endpoint(replies)
    monkeypatch.setattr("urllib.request.urlopen", endpoint)
    monkeypatch.setenv("DB_SCRIPT_TOKEN", "fake-token")
    monkeypatch.setenv("EXPORT_VERIFY_ATTEMPTS", "5")
    monkeypatch.setenv("EXPORT_VERIFY_DELAY_S", "0")  # no real sleeping in tests
    code = _verify_code()
    out = io.StringIO()
    exit_code = 0
    try:
        with contextlib.redirect_stdout(out):
            exec(compile(code, "verify_step", "exec"), {"__name__": "__main__"})
    except SystemExit as exc:
        exit_code = exc.code
    return out.getvalue(), endpoint.requests, exit_code


def test_transient_500_is_retried_and_the_run_continues(monkeypatch):
    """Run 51578287291 died on one host 500; the same bytes pinged fine 5h earlier."""
    text, requests, exit_code = _run_verify(monkeypatch, [
        ("http", (500, SERVER_ERROR_HTML)),
        ("ok", json.dumps({"status": "ok", "ping": True})),
    ])
    assert exit_code == 0, text
    assert len(requests) == 2, text
    assert "attempt 2/5: HTTP 200" in text, text
    assert "ping=true" in text, text


def test_a_persistent_500_still_fails_the_run_and_lists_every_code(monkeypatch):
    """Retrying must not turn a genuinely broken deploy into a green run."""
    text, requests, exit_code = _run_verify(monkeypatch, [("http", (500, SERVER_ERROR_HTML))])
    assert exit_code == 1, text
    assert len(requests) == 5, text
    assert "HTTP codes: [500, 500, 500, 500, 500]" in text, text
    assert "Nothing was exported" in text, text


def test_transport_failure_is_retried_too(monkeypatch):
    text, requests, exit_code = _run_verify(monkeypatch, [
        ("transport", "connection reset by peer"),
        ("ok", json.dumps({"ping": True})),
    ])
    assert exit_code == 0, text
    assert "attempt 1/5: HTTP 0" in text, text


def test_403_is_fatal_on_the_first_attempt(monkeypatch):
    """A token mismatch cannot heal by waiting; burning the budget on it hides the cause."""
    text, requests, exit_code = _run_verify(monkeypatch, [
        ("http", (403, json.dumps({"error": "Forbidden"}))),
        ("ok", json.dumps({"ping": True})),
    ])
    assert exit_code == 1, text
    assert len(requests) == 1, f"403 was retried {len(requests)} times: {text}"
    assert "DB_SCRIPT_TOKEN" in text, text


def test_200_without_ping_is_not_a_pass(monkeypatch):
    text, requests, exit_code = _run_verify(monkeypatch, [
        ("ok", json.dumps({"status": "ok"})),
    ])
    assert exit_code == 1, text
    assert len(requests) == 1, text
    assert "without ping=true" in text, text


def test_export_step_clears_the_previous_runs_artefacts_first():
    """/tmp survives on this reused runner; a skipped export must not leave old state."""
    block = _step_text(EXPORT_STEP)
    mkdir = block.index("mkdir -p /tmp/db_sync")
    assert block.index("rm -rf /tmp/db_sync") < mkdir, (
        "the export step no longer clears /tmp/db_sync before writing: Upload globs "
        "/tmp/db_sync/*.b64gz, so a database that failed today can be mirrored from an "
        "older run's dump"
    )
    assert block.index("rm -f /tmp/db_sync_status.json") < mkdir, (
        "a stale /tmp/db_sync_status.json lets the always() Summary report a previous "
        "run's numbers for a run that exported nothing (run 51578287291 claimed 6/8)"
    )
